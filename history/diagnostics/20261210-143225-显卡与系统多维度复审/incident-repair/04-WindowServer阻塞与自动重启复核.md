# WindowServer 阻塞、卡顿与自动重启复核

日期：2026-12-10。状态：事故链确认；导致原始 GPU 停滞及恢复后队列无法收敛的分支尚待闭环。恢复链调查已按超过 45 分钟告知并获用户同意。

## 已证实的链条

```text
RCS 原生超时（随后也出现 CCS 未完成工作）
  → GPU reset / 共享 reset 域恢复钩子运行
  → 仍有 stamp 未完成
  → IOServiceTerminateThread 持有队列相关 mutex，等待 finishEvent/waitForStamp
  → WindowServer 主线程提交工作也需要该 mutex，因而阻塞
  → 两次 watchdog induced crash / 120 秒无 checkin
  → userspace watchdog panic，系统自动重启
```

14:58:07 原生 gpuRestart 指向 WindowServer/RCS context 7；14:58:04 原生日志已记录 RCS index 1/17 和 CCS index 28 硬件错误。首个原生 UI 超时索引是 RCS 1。CCS 28 提交 1076、返回 1061，相差 15，之后重复超时。不能把较晚冻结的 CCS 记录误当成最早 RCS 原因。

两份 watchdog 堆栈（15:00:39、15:01:19）均显示 WindowServer 主线程经 HDR4.4 的 `hook_cb_commitAndWait +64`、原生 Metal/IOKit 提交进入内核后等待 mutex。持有者内核线程 111 为 `IOServiceTerminateThread`，路径为：

```text
IOAccelCommandQueue::stopLocked
  → IGAccelCommandQueue::commandQueueStop
  → IGAccelEventMachine::finishEvent
  → IOAccelEventMachineFast2::finishEvent
  → IOAccelEventMachine2::waitForStamp
```

原生 TGL 与 IOAccelerator 二进制 UUID 已匹配后再符号化，相关反汇编和原始堆栈保留。panic 明确为 WindowServer 连续 120 秒无成功 checkin，且已有两次 induced crash。15:03:39 进入新启动。

鼠标仍顺滑而拖窗/启动程序明显卡，符合合成/提交路径阻塞、指针显示仍能更新的现象；单凭体感不能定位到某一条 GPU 指令，但它与上述真实锁链相符。

## 排除的误解

- HDR 包装函数出现在栈中，说明调用经过它，不等于它持有内核锁或制造了初始 GPU 故障。
- recoveryCount 当时仍为 0，和真实原生 reset 报告并存，因此只查这一项会漏报。
- 恢复钩子的计数为 1，表示确实执行过；其中 sibling replay 计数不能证明实际重放，见 [RCS 复核](02-RCS历史复发与恢复边界复核.md)。
- 新启动后的零计数只是新启动快照。旧事故继续保持 open，不自动宣称修复验收。

## 已采取的处理与边界

已修复 CCS gather 的不配对 ForceWake 引用并写入 EFI；原生调用分支的 CPU 指令克隆验证通过。该缺陷可能破坏后续诊断/恢复时的引用完整性，但不能据此认定它引发了最早的 RCS 停滞。

已修复独立候选中的提交 TLS、预初始化 TLS、MSAA 失败重试、managed 临时快照异常释放缺陷；见 [用户态修复记录](03-用户态异常分支修复与独立验收.md)。当前在用 4.7/4.4 未替换。

没有强行解除 mutex，也没有让 waitForStamp 无条件成功。teardown 等待时可能仍存在硬件在用的映射、资源或待重放批次；直接跳过可能造成提前释放、内存破坏或新的 panic。修复需要让原生完成/失败回收机制取得一致状态，而不是隐藏等待。

## 现场与时间使用

原始 GPU 报告、冻结记录在 [145807 现场目录](../evidence/145807-CCS新故障)，panic、两份 spin/ips、符号化证据在 [自动重启后目录](../evidence/自动重启后)。事故期间曾跨启动，旧 uptime 不使用新启动 uptime 换算；绝对时间采用原生日志，先后间隔只在同一启动内比较。

15:55 的只读复核仍为 v9x，当前启动未发现新的原生 gpuRestart，阶段检查通过；v9y 加载验收仍待用户正常重启。详见 [当前阶段回执](rcs-recurrence/runtime-20261210-155516.json)。该状态不关闭旧事故。
