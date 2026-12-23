# GGTT 后台任务的所有权与停机修正（离线）

本轮完成了实际源码修正和接入副本编译，睡眠自动重启尚未修复。这里没有可安装 kext、EFI 配置或安装器；没有执行任何电源动作。当前机器上的 B366 除零防护和其他修复未因本轮工作改变。

## 发现与实现

当前 B366 源码的 v71EmrEnforcer 在每轮结束时分配新的 thread_call 并安排下一轮，没有保存统一取消句柄，也没有释放已结束的 call 对象的路径。其 IOService retain 是沿任务链传递的，不等于 timer 对象已释放。源码清单证明这个所有权缺口；本轮没有测量实际泄漏量，也没有把它指定为睡眠复位根因。

仅把代码改为“保存句柄，再 cancel_wait”仍不足够。已核对本机精确内核：普通 call 在成功取消 pending 时可以直接返回，不保证另一个正在执行的回调已经结束；ONCE call 则进入等待当前回调结束的分支。后续续挂仍须由调用方关闭准入。Apple 的 [thread_call.c](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/thread_call.c) 用于对照通用语义，当前机器的判断依据是 Boot KC 精确字节，而不是把上游源码当成本机版本。

`PeriodicThreadCall.hpp` 与 `KernelThreadCallRuntime.hpp` 实现：

- 一个永久保存的、设置 ONCE 的已分配 call，避免自身回调重叠；仍用原先的 HIGH 优先级和 50ms 周期。
- 关闭准入与安排下一轮使用同一把锁，关闭之后不再续挂。正在执行的本轮可以退出，暂停返回前等待完整运行时回调结束。
- 等待放在自身状态锁外；拒绝从本回调自己的栈等待自己，拒绝基本的不可睡眠上下文。它不能自动证明不存在其他驱动锁依赖。
- 一个明确的 IOService 所有者 retain，初始化失败不泄漏；关闭后才释放。释放 call 失败时保留所有者，保持停止状态供重试；最终状态先于 IOService release 发布，避免析构重入访问已释放的 call。
- body 表示终止后不自动重开；不以等待超时、mmioValid 或调用 resume 本身证明硬件已经恢复。

`integration/src/NootedGreen` 是从 B366 构建源码复制的隔离副本。只有 kern_gen11.cpp 和新增的两个头文件不同：v71 的新建下一轮链改为上述所有者；MMIO 指针有效性检查提前到首次访问之前。GGTT 安全页、PTE 写入和 TLB flush 的整个原保护代码块逐字一致，未改 BCS/GGTT/UI/除零防护算法。原 B366 项目源码没有改动，风扇模块和 EFI 未改动。

## 已完成的验证

| 验证 | 结果与边界 |
|---|---|
| ASan/UBSan | 8 组场景及 300 轮暂停/恢复通过；用户内存中的活动计数充当硬件访问，不是真 GPU |
| TSan | 同一套 8 组场景及 300 轮通过；未报告线程竞争 |
| 关键竞争场景 | 关闭撞上执行中 body、已续挂但运行时尚未结束、暂停期间迟到调用、回调自等、分配失败、释放失败及释放时析构重入 |
| 引用/句柄 | 300 轮使用一次 call 分配和一次所有者 retain；最终配对释放，回调并发峰值为 1 |
| 内核适配对象 | 以已有 MacKernelSDK 编译成功；对象未链接或执行 |
| NG 接入编译 | 整个 kern_gen11.cpp 编译成对象成功；未链接 kext |
| 同参数基线对照 | 基线与接入副本均147条警告，未新增警告消息或动态全局初始化器 |
| 符号依赖 | 接入对象新增的5个依赖，以及完整停机适配对象的12个依赖，均在当前精确内核中导出 |
| 原生检查 | 7组固定字节检查通过，包含 ONCE 分支、普通取消的提前返回、等待 helper、释放拒绝条件与自等/中断检查 |

`verify.py` 提供分开的可复现检查：asan、tsan、kernel、prepare-integration、integration、baseline-compare、native。prepare-integration 拒绝覆盖已存在的接入副本。`source.diff` 和 `integration-source-verification.json` 记录源代码范围。

## 尚未具备的试机条件

接入副本尚未从真实电源路径调用 pause/resume，也未连接驱动终止时的 shutdown。它因而不是完整的驱动生命周期实现，不能用于装机。Ended 状态下的最后一个所有者 retain 需要未来经核对的 teardown 路径释放；不能把任意 stopGraphicsEngine 调用当作对象终止。

进入睡眠前，必须找到早于真实降电、不会过早撤掉 GGTT 保护、且没有相关锁依赖的排空位置；PM 的超时继续行为也必须被处理。恢复或取消睡眠时，需要同一周期的 GT/显示域可用证据，并保证首次 GPU 命令前已有 GGTT 安全保护。仅看到 systemDidWake 函数返回、全零/全FF寄存器或映射有效，都不能单独担任这个证据。

本轮只接入 v71 所有权。xeFwIdleWorker、xeRetryWorker、fbTimingsWorker 和 AUX 等其他可访问硬件的异步任务仍须分别处理。没有把旧 S4 门控改名试机，也没有暂停/删除原机器正在运行的 GGTT 保护。

下一步是核对上述真实电源入口、取消路径、恢复条件及其他任务依赖，再决定能否构造一个可试机候选。现有一次睡眠授权已用完；本轮新增睡眠次数为0。
