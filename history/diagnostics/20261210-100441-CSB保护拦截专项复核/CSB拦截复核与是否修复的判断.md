# CSB 保护拦截复核：目前不新增功能修补

2026-12-10。以 v9u 整夜验收保留的 22 条去重 BCS 拦截为对象，核对实际生产封装、本机精确原生驱动和后续事件。旧档案和驱动均未改动。

**判断：这批记录不足以支持新增调度修复。应保留 CSB guard 和既有 A2I 重同步；关闭 guard 或一律丢弃匹配 pending 的通知都会破坏现有保护。此次没有修改内核、EFI 或采集器，不需要因此重启或重复睡醒。**

## 22 条记录究竟是什么

按同次 boot session、trace sequence 去重，从原快照重新拼接窗口，得到全部 22 条的原生转换输出均为 `[0x18,0x600000c0]`，通知中的 context ID 为 6，tag 均为 CSBX。它们走的是 ActiveToIdle（A2I）处理入口，不是 22 次 GPU 重置，也不是 22 个已证实丢失的拷贝。

| 分类 | 数量 | 适用处理 |
|---|---:|---|
| active 与 pending 均无可识别上下文 | 17 | 不把无法匹配的通知传给原生有效性检查；重同步没有目标 |
| active 无可识别上下文，pending ID 与通知相同 | 5 | 与既有重同步目标相符；保留这条处理路径，不能一概当重复通知直接丢弃 |

22 条均有后续提交记录，整夜累计 UI timeout、BCS switch/idle 等待超时、GPU recovery、人工补完成入口和 retiredTotal 均为 0。部分下一次提交间隔跨维护休眠，不能把数秒间隔直接当作执行延迟。

原始事件字段与后续 bank 见 [replay-cases.json](replay-cases.json)。本轮没有把每份重叠快照中重复出现的同一 sequence 当作多次新故障。

## 为什么不能去掉 guard

重新确认本机 AppleIntelTGLGraphics 二进制散列与前一轮 donor 一致，直接读取原生反汇编：

- `ContextStatusBufferValidate` 在 0x3c3ea 读取 EL0；为空时转入 cold.1。
- cold.1 在 0x90a53 调用 `_panic`，错误为 `EL[0] was invalidated!!`。
- context ID 不匹配进入 cold.2，同样调用 `_panic`。
- 若工作项存在但 context 本身无效，后续解引用也不安全，不能为了消除计数强行放行。

所以“有 CSBX 记录”本身不是需要关闭保护的证据。相反，无效 active 状态下直接调用原生 A2I 正是这层保护要避免的路径。精确入口及两个 cold 分支的 `.asm` 原件保存在本目录，身份见 [donor-identity.json](donor-identity.json)。

## 五条 pending 匹配是否被误丢弃

生产路径不是 guard 返回 true 就一律结束：`xeCsbA2I` 会先尝试 `xeCsbResync`，再重新验证，最后才转交原生 A2I。

重同步要求 current 工作项为空、pending context 存在且 ID 相同、bank 在 0/1、原生 I2A 入口可用且没有禁用参数。原生 I2A 不仅切换 bank，还可能清理等待队列及引用，不能在自定义代码中仅翻一个 bank 来替代它。

五条记录后的下一份上下文事件都表现出对应 bank 切换：

| Guard sequence | 原 bank | 后续 bank |
|---|---:|---:|
| 613390 | 1 | 0 |
| 613426 | 1 | 0 |
| 614799 | 0 | 1 |
| 615045 | 0 | 1 |
| 615081 | 0 | 1 |

未见 CSBY（重同步后再次验证失败）记录，且后续提交继续推进，没有 BCS timeout。这与现有重同步起作用相符，没有证据证明这五条完成事件被误丢后造成阻塞。

**证据边界：** 事件 3072 保存 context ID，不保存完整 EL 工作项指针；“无 context ID”不能严格等同于“工作项指针一定为 null”。五条 bank 切换也不是单独的 I2A 函数调用日志。因此这里是加强的间接证据，不能升级为精确计量到五次独立原生重同步调用。早前“满足重同步谓词”的表述应按这个边界理解。

## 实际封装函数离线回放

从当前 v9u 文件逐字提取 guard、resync、A2I wrapper，使用这 22 组真实事件/上下文 ID，执行 ASan/UBSan 主机回放：

- 现有策略：17 条无匹配者过滤，5 条匹配 pending 者经 I2A bank 合同模型后交给 A2I 一次，无无效原生调用。
- 反事实关闭 guard：22 组 active 无效状态都直接进入原生校验条件，不能靠去掉保护解决。
- 反事实关闭 resync：5 组匹配 pending 的完成无法由这条路径处理，说明不能把所有 CSBX 都当纯重复丢掉。

见 [replay-results.txt](replay-results.txt)、[replay-extraction.json](replay-extraction.json)、`test_csb_replay.cpp`。源函数哈希和实际 donor 身份已固定。

原生回调桩只模拟已核对的 bank/EL0 验证合同，不模拟全部引用计数、等待队列、GPU 或完成内存；active 缺失按空工作项建模。回放验证现有封装的分支行为，不是制造硬件 CSB 故障，也不是证明整夜五条实际都调用了 resync。

## 当前运行态与是否修改

本轮只读检查 [runtime-current.json](runtime-current.json) 全项通过，仍为 v9u UUID `4008234D-CBD0-3FCF-80CD-FE27B7BA89BE`；BCS 原生完成策略仍启用，GPU recovery、ACK 超时、BCS switch/idle 超时、人工完成阻止入口均为 0。

额外检索统一日志未返回 CSBR/CSBX/CSBY 明细，不能因此否定 RAM trace。源码中的调度日志 worker 最多运行约 2400×250 ms，且详细打印有门控；本次最早 guard 在约 600.942 秒单调运行时间附近，持续日志覆盖存在边界。没有为获取计数而打开高频日志或重新部署内核。

目前采用以下判断：

- **保留现有 guard 与 resync，不新增功能修补。** 在原生会断言失败的状态下继续保护，同时让具备目标的 A2I 有重同步机会。
- **保留一个观察项：维护睡醒时的 A2I 通知与软件槽位为何暂时不同步。** 现有样本表现为被保护/恢复后继续运行，未证明它造成数据丢失或等待卡死，不能贸然清空队列、强制 LOAD 或人工推进 stamp。
- 若将来相同事件紧接 timeout、CSBY 或 pending 长时间不推进，届时才有依据增加原生 I2A 调用前后/guard 最终处置事件，与首故障 trace 一起判断。当前无需用户再做一次相同睡醒测试。

本结论只覆盖这批已保留记录及当前正常运行情况，不代表所有未来 CSB 异常都安全，也不证明最初绿屏的唯一根因。
