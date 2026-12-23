# 下一阶段 PM 原生绑定边界

`python3 verify.py` 检查4个入口profile及精确顺序。只读取已有工作区分析图像，没有机器查询、EFI修改、代码加载或电源动作。当前通过数量见 `verification.json`。

## 新发现：停止入口被错误当作复位专用

精确TGL图像中直接到 `stopGraphicsEngine` 0x267ac 的已解码调用边恰有3条：

- 0x2645e：`IntelAccelerator::stop(IOService*)`，服务退出。
- 0x2aa6a：`IntelAccelerator::setPowerState(0,...)`，电源关闭。
- 0x7deae：`IGAccelDisplayMachine::displayModeWillChange`，显示模式变化；其配对 `displayModeDidChange` 在0x7dec0调用start。

原TGL `systemWillSleep` 0x28916没有直接call stop。scheduler5 WillSleep转基类scheduler WillSleep，后者取消原生timer、disable event source并清450；bridge WillSleep是finishAllStamps(0x2b)再disable IRQ bridge。这些事实不排除未解析的间接路径；不能把完整睡眠简单等同一次通知回调。

当前B366/直接LRCA候选的自定义stop wrapper在调用原生stop之后，无条件走非realTGL的复位后处理：恢复保存的 `RCS_CTL|1`、清ERROR、写EMR和CSB指针。因此在真正power0调用同一个入口时，原生刚停止的引擎会遭遇本应为stop→start复位/模式重设服务的后处理。这是具体可修的不区分调用原因问题；尚未证明它就是原始1F复位根因。

建议为power0建立严格作用域：**同一accelerator对象、同一当前线程，在原生setPowerState(ordinal==0)同步调用期间**，使该作用域内的stop wrapper完整调用原native stop一次，并跳过reset专用重启后处理。IOService::stop可另有teardown作用域。普通模式切换/常规reset继续保留原行为，不能用全局bool一概跳过所有stop。

power0原生序列为 schedulerWillSleep→stolen purge→bridgeWillSleep→stop。stop返回后原生只清+0x1c54，再trace unlock、unlock_busy、IOLockUnlock、写+0x1280=0、return0；不需要自定义补start或重启RCS。最安全的边界是继续让原setPowerState执行其完整尾段，不从wrapper越过或复制这些native步骤。

另一个更小的实现选择是在现有stop wrapper入口捕获当前调用者返回PC：精确power0 callsite后的PC为TGL base+0x2aa6f，IOService stop后的PC为base+0x26463。经过UUID、callsite机器码和运行基址验证后，可以只识别这两个native原因，省去新增power hook与跨调用全局状态。应在hook函数本体读取 `__builtin_return_address(0)`；在普通helper中读取会得到wrapper内部PC。入口route跳转不改变原始caller返回PC，调用original trampoline后的新返回PC不能替代入口保存值。模式变化是tail jump，保留上层caller返回PC，不会误匹配这两个固定位置；未知调用者继续保留原路径并计数。此法仍需审查最终编译码和普通启动实测分类，当前报告仅验证native位置。

## 可绑定位置

| 入口 | 图像与地址 | 用途 | 限制 |
| --- | --- | --- | --- |
| `IOGraphicsAccelerator2::system_will_sleep(int,bool)` | IOAccel UUID 6C4A16B1…，VA 0x14ba6144，图像偏移0x41144 | `bool=true`进入原函数前关闭所有自定义worker admission，再分组排空；此时尚未取得本函数的accelerator+0x88锁 | 不能称调用者不持其他锁；等待仍要审查worker调用图 |
| `IOGraphicsAccelerator2::system_did_wake(int,bool)` | 同图像，VA0x14ba63a0，偏移0x413a0 | `bool=true`返回后记录wake通知完成；原函数此时已释放+0x88且清除sleeping位 | 返回true不等于引擎启动成功；false参数的成功仅为逐FB通知确认 |
| `IntelAccelerator::setPowerState(unsigned long,IOService*)` | TGL UUID BA3AA1C0…，0x2a9b6 | power0入口可在本函数取得+0x88之前关闭/排空；power2返回后记录硬件power路径完成 | 此函数无条件返回0、无条件写+0x1280=ordinal，因此二者都不是启动成功证明 |
| `IntelAccelerator::stop(IOService*)` | 同图像，0x263c8 | 原函数取得+0x88和释放scheduler/bridge前关闭并终结worker | 需要完成其他异步调用退出；本报告不证明完整teardown |

实际Lilu Auto最小跳转5/6/14字节，对上述入口需要搬移的完整原始字节分别为：6/6/14、6/6/15、6/6/16、6/6/16。所验证前缀没有RIP相对操作、相对控制流或已知直接内部入边。没有静态证明所有动态间接入边；`verification.json`明确记录扫描范围。

不要选TGL `systemDidWake` 0x2897a作为通用14字节hook：其0x28997回边进入0x28985，落在最长搬移区内部。

## 哪些关闭无需证明GPU idle

`beginPause`仅关闭未来软件回调的admission，不主动写硬件；在有序生命周期owner、非自身回调、可睡眠线程条件下，三个worker都能先关闭。`finishPause`等待的是CPU callback完整退出，也不应依赖“GPU idle”判据；它必须在未持有任何callback所需锁的地方运行。不能把已证明“尚未取得+0x88”扩大为“所有等待依赖均已排除”。

- **FW idle watchdog**：提前停掉泄漏ForceWake释放器，不需要先证明GPU idle；停掉不会执行一次额外drop。已经运行的body可能持Apple FW锁、gFwLock并做有界ACK轮询和IORegistry属性发布，需要完整返回后才可调用原PM路径。停掉后旧ForceWake计数如何归零仍由原生power路径/单独同步处理，不能伪造release。
- **fbTimingsWorker**：已终结时只需等待runtime epilogue并保持Ended，不得在wake强行重开。尚在运行时涉及matching/iterator、native timing conversion、OSArray/OSData和IORegistry写入；关闭CPU任务不需要GPU idle，但若任意这些操作依赖PM调用者持锁，就不能在该栈上cancel_wait。初次启动可能还没到Ended；不能仅凭正常桌面猜测已终结。
- **V71/V116 worker**：停掉本身不改表，但它承担GGTT[0] dummy页周期保护。机械排空无需GPU idle；功能上必须明确在它停止的窗口里，是否还有原生GTT重写或已在运行的GPU命令依赖该保护。不能声称停止三个worker就使GPU安全静止。直接LRCA候选只移除了三处自定义借用，没有控制所有原生writer。

因此首个可控候选范围应严格为 **worker admission/完成等待**；现有同步wrapper和直接LRCA路径继续按原生调用时序工作。它不应承诺“所有MMIO关闭”，也不应因worker已停就返回虚假的原生睡眠/PM成功。

## 唤醒次序与最小恢复条件

真实power2路径在持+0x88时依次调用scheduler `systemDidWake`、bridge `systemDidWake`、`startGraphicsEngine`，随后释放+0x88，再写+0x1280并返回0。原生start在返回之前已经发出三次stamp；当前已有的 `Gen11::startGraphicsEngine` wrapper保留了原始返回值。

这意味着将所有同步/direct LRCA硬件入口关到outer DidWake返回后，会跳过原生首批stamp所需的修复。这一阶段应只暂停worker，保留同步native/direct LRCA入口；进一步门控这些入口需要另外一个可证明硬件已准备好的、原生首提交之前的最小许可窗口，本报告尚未证明该窗口。

恢复worker至少需要同一设备、同一power epoch内的联合软件事实：

1. 原生power2进入过从power0到on的实际分支，并已返回、释放+0x88。
2. 该分支调用的原生 `startGraphicsEngine` 实际返回成功。应在既有wrapper中捕获原始返回的低字节/精确bool语义；`setPowerState`丢弃结果，不能从它的0返回或+0x1280=2推断。
3. 如本epoch收到了outerWillSleep(true)，则outerDidWake(true)也应完成，sleeping软件位已清除。
4. owner没有更新的sleep/stop/teardown epoch；所有旧callback已排空，依赖对象/映射仍归当前设备所有。
5. 这些软件事实仅用于恢复该组worker；它们不等于独立证明每个GT/display域持续上电。恢复时仍不得以mmioValid代替电源契约。

由于outer wake与power2的先后顺序不能凭各自函数内容确定，应分别记录事实，由二者后完成的一方检查同epoch联合条件；不要在原生+0x88锁内等待另一条路径。

取消睡眠/提前唤醒若没有发生power0→power2，不会产生新start成功token。应单独证明原awake token在该epoch仍有效且实际硬件从未被关闭；否则保持worker关闭并记录“取消路径待恢复”，不能靠bool=false的wake/sleep通知解除。对有GGTT安全保护职责的worker，长期保持关闭本身也要纳入功能风险，不能把它当作完整修复。

## 尚需集成证明

- worker体的全部等待/锁依赖与上游PM调用者持锁关系；仅前缀和本函数锁顺序不足以完成这一点。
- 合并后的epoch/owner串行化与取消睡眠策略。
- V116暂停窗口内原生GGTT writer和GPU消费者的保护方式。
- 未经实机睡眠/唤醒，本报告不宣称睡眠修复或可立即开展完整睡眠测试。
