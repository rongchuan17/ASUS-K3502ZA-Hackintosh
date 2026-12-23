# AUX/VDD 本轮实质核查

本目录仅分析工作区中精确 B366/B96A 图像、写独立宿主模型和报告。没有改主源码、EFI、系统驱动，没有重启或睡眠。可复核入口是 `python3 audit_aux.py`；26 项精确字节/直接调用核查、70 项宿主返回策略案例通过 ASan/UBSan。模型不访问硬件，也不证明供电正确。

## 1. 新查明的返回值契约

原生 `enableVDDForAux` 的 ABI 应为 `IOReturn (AppleIntelBaseController *controller, AppleIntelPort *port)`，即两个指针入参、32 位状态返回。B366 仍将它路由到 `void releaseDoorbell()` 六字节空函数。

对 B96A 整个文本段的直接 call/jmp 扫描只找出两个 enable 和两个 disable 引用（见 `native-vdd-direct-references.json`）：

| 调用者 | 返回传播与分流 |
|---|---|
| `AppleIntelPort::getDDCBlock` | `0x2e297` 调用；`0x2e29c` 只拒绝 Timeout；`0x2e35b` 保存 EAX 到 R15D；调用 displayPortReadEDID；`0x2e37f` 只在保存值为 0 时走 `0x2e3e1` 的原生 disable。Timeout 转成 `0xE00002C7` 返回，未做 EDID 读。 |
| `AppleIntelFramebuffer::getOnlineInfo` | `0x42e56` 调用；`0x42e5b` 只拒绝 Timeout，超时分支把 online 输出清零；`0x42f56` 保存 EAX 到 R15D；做 fbGetDDCBlock/可能的 getDPCDInfo；`0x431b6` 只在保存值为 0 时走 `0x431cd` 的原生 disable。 |

因此 0 同时表示“可继续，并由本层最后释放 VDD”，不只是成功；原生 `0xE00002EB` 表示此次无需新获取，继续但不释放。其 SDK 名称是 **kIOReturnAborted**，不是 AlreadyOpen，必须按此函数的局部语义理解。

`Unsupported`、`NotReady`、`NoPower` 均是“非 Timeout、非 0”，这两个调用者仍进入 DDC/DPCD，且跳过 disable（见 `caller-status-matrix.json`）。**常量返回 Unsupported 不构成安全拒绝；常量 0 会让从未获取供电的 stub 获得释放权；常量 Timeout 虽能阻断，却会损害内屏枚举。现阶段没有可直接替换主源码的、语义成立的常量返回修复。**

还查明了原生 call 前的 EAX 来源，避免夸大它的现场影响：第一个调用点前 RAX 是 `gController` 的地址（`0x2e28a`）；第二个唯一直接入口继承 port 配置指针（`0x42b9a/42ba1 → 42c00 → 42e44`）。若已安装的路由跳转保持 RAX，空 stub 会返回这些值的低 32 位，通常会走继续且不释放的分支。本轮未读取实机路由字节或加载地址，不能把 call 前值当作实际 stub 入口值，更不能声称本次曾实际误 disable。

原生 enable 写 VDD 位后还有 HPD timeout 分支；该分支到返回以及这两个立即调用者的 timeout 路径中，没有调用 disable。任何未来重实现都必须明确自身新获取失败后的清理，不能假定调用者会清理。尚未证明更高层最终清理行为。

## 2. 对象初始化与生命周期边界

| 字段 | 本轮新增静态证据 | 尚不能声称成立的内容 |
|---|---|---|
| C40 | 原生 start `0x5b03e` 写入新分配的 RegisterAccessManager；C70 保存 IOMemoryMap (`0x5b010`)，9B0 保存其 virtual address (`0x5b024`)，随后传入 manager init。精确 manager init `0x8d1d0` 把原始地址保存在 manager+50。 | C40 非空不表示映射、硬件供电或 sleep 通知阶段有效。 |
| E62 | 原生 start `0x5bd94` 调用 getBuiltInPort，`0x5bdab` 把“是否非空”写成 E62。它表示找到内置端口。 | 它不是“当前面板已通电”或“provider当前就绪”标记。 |
| D60 | 原生 start `0x5be13` 按索引存入 AppleIntelFramebufferDiags 对象，并调用 framebuffer init。D60 是 framebuffer 对象数组首项，不应再泛称未知 panel provider。 | 单凭启动分配不能证明每个 PM/teardown 并发时仍能解引用。 |

原生 stop 在 `0x61a51/61a67/61a6a` 释放并清空 C70 映射；该函数没有直接清空 C40 或 9B0。manager init 又只是保存原始映射地址。因而一个仍非空的 manager/raw pointer 完全不能代替映射所有权检查。这是具体可实施要求：所有异步/自定义硬件操作必须在 stop 原路径释放 C70 **之前**完成关准入和排空；不能仅在 callback 内检查指针。

`native-field-references.json` 是全图像字段位移候选索引，共 852 项，其中其他对象可能使用相同位移，不能把它当 852 条 controller 生命周期证明。完整 start/stop/manager init 反汇编已单独存档。

## 3. adlpDcExit 与主线修复的交叉点

精确 B366 证实两个真实直接调用：

- `hwRegsNeedUpdate → adlpDcExit`：NG `0x1c4b2`，源码 6683–6684。只检查 `dmcIsAdlp`，当前配置使用 ADL-P DMC；该同步入口需要纳入自定义 MMIO 操作准入，单独排空 timer 不能封住它。该 wrapper 后面本身还读 MMIO（如 6715），所以只在 adlpDcExit 内加一个布尔早退仍不覆盖整个自定义前置逻辑。应在 wrapper 的自定义部分取得同一 lease；关闭时跳过自定义硬件动作，保留原生函数的原有调用/返回关系，不伪造 hwRegsNeedUpdate 返回值。
- `v60GpuHealthMonitor → adlpDcExit`：NG `0x36f90`，源码 10903、10946–10947。要求 V60 monitor 已启用，且仅 count=3/30 的诊断块中可能触发。V60 默认随 `ngreenexp`，当前交接参数没有 V60/exp 开启项，不能无证据把该路径称为现场活跃。未来候选仍应统一管控，避免参数改变后绕过门控。

`adlpDcExit` 会写 power wells 和 `PP_CONTROL=0x67`，只有 `dmcIsAdlp`、映射和 DC_STATE 非零检查，没有 PM 准入检查。不能只用“sleep时不重新排timer”替代它与当前在途操作的排空。

## 4. 可实施方案与精确阻塞项

本轮产出的 `return-policy-model.cpp` 以准确 ABI 的返回策略为目标，证明以下必要条件：无 PM lease、对象存活、power-domain 引用、硬件就绪之一时，必须返回旧调用者真正识别的 Timeout；只有受保护地证实 preexisting VDD/panel-on 才能走原生 Aborted 分支；只有本次完成获取并有对应清理责任时才返回 0。它仅是可审阅的策略模型，不能安装。

实际适配仍缺三个具体绑定：

1. 在两个调用入口确立并持有哪个原生睡眠/供电锁或 power-domain 引用，保证读到的 VDD/PP 状态不会随后被并发关电；单靠新建 PM bool 和 MMIO 指针不够。
2. 新获取失败时怎样在同一所有权下撤销 VDD、且不关闭别人原本已持有的供电；包括 HPD timeout 清理。
3. 对 PM drain 和 stop 的共同生命周期绑定，确保 adlpDcExit、自定义 AUX 亮度、其他自定义 MMIO 不再绕行访问正在下电的设备。

所以现在应把第 3 项并入 worker 主线先实施；AUX 本轮已从“泛泛缺现场”缩到具体的锁/供电引用/失败清理绑定。不要把常量 Unsupported、裸回原生函数或只改 C++ 返回类型称为 AUX 所有权修复，也无需为验证这些错误常量安排一次睡眠。
