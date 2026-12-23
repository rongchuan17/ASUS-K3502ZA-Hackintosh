# B366 异步任务覆盖表

本轮完成固定源码、逐个排程点和当前归档参数分支的复核。睡眠复位尚未修复；本目录不含安装候选，没有读取或操作实时 EFI、GPU、电源或风扇。

固定输入为 B366 `kern_gen11.cpp`（SHA256 `544f3c2229b8de74a92a956641252c9189f710076e08a0bb51bbaace63fbbce4`）及 2026-11-03 01:08:52 的归档快照（启动 `6AF00974-EDEF-4CD8-B9D5-6E59320F651B`）。配套头文件、CPU 电源源文件和快照均有固定哈希，变动时脚本拒绝继续复用注释。

## 结果

主文件共 **18 个分配点、22 个 enter 点、0 个 cancel/free 点**，对应 **15 个回调：12 个具名、3 个匿名**。每个点均有行号、完整参数、所在函数及任务归属；回调有源范围/哈希、保守本地调用闭包、间接调用边界、硬件域、锁、生命周期、当前参数下的活动资格及未知项。所有源级排程点都已归属，不等于所有原生调用的硬件可达性已经证明。

| 任务 | 当前归档参数下的判断 | 下一步覆盖要求 |
| --- | --- | --- |
| v71 / GGTT enforcer | 成功非 TGL 加速器 start 后可启用、50 ms 永久续挂 | 主线；保留 GGTT 安全保护，关准入/排空/恢复及终止所有权完整绑定 |
| forcewake idle | 参数允许，仍取决于精确符号/路由及分配成功 | 确认 gRc6FwOn；Apple FW 锁→gFwLock、硬件等待与排空上下文 |
| fbTimings | fixbootmode 开启；可已完成，尚无本轮实时状态 | 原生间接 CRTC 调用、display 域、对象写入和完成状态 |
| cs-state | xefix submit 可启动，名义 10 分钟有限任务 | 软件对象/日志任务，仍须处理原生对象生存期；不能笼统称硬件写任务 |
| boot-hold timeout | 默认允许，取决于 boot hold 是否进入/完成 | 匿名回调可写显示寄存器；完成或安全门控需证据 |
| boot-diag 10s / 40s | 两个独立匿名一次任务，无 opt-in 门槛 | 通过 helper 读显示和 fence MMIO，不能仅凭“诊断”忽略 |
| IRQ watchdog | 非 TGL start 可调度，静态总计 5 次续挂上限 | 必须证已结束或纳入门控；不能当永久任务，也不能按启动年龄直接排除 |
| topology / blit publish | 按需、后者还取决于 patch 成功 | 无直接 MMIO；raw service 指针与 property/终止锁仍待绑定 |
| bundle publish | 成功 start 的 T+3 秒一次任务；有 retain/release | 回调无直接 MMIO，但末次 release 可析构；call 本身没有 free |
| retry | **唯一 enter 被缺失的 -ngreenelsqretry 禁用；可能分配句柄** | 记录当前不活动；任何未来开启必须重做覆盖 |
| legacy xeAuxBlApply | **-ngreenasuspanel 提前返回且缺 numeric ngreenauxbl，分配/enter 不成立** | 与当前同步 ASUS AUX 分开处理 |
| V60 / V45 | 当前缺 experimental/V60 参数，两层门槛关闭 | 保持关闭；其源码仍入清单，不作为当前活动原因 |

两个必须纠正的旧表解释：

1. `xeRetryWorker` 旧注释提到 `-ngreennoelsqretry`，实际当前代码在 849–856 行要求显式 `-ngreenelsqretry`。当前并未开启。分配句柄不证明执行过回调。
2. `-ngreenasusauxbl` 打开的是 `Gen11::asusHwSetBacklight` 同步 AUX 路由，不是 legacy `xeAuxBlApply`。当前 ASUS AUX 路径和 `adlpDcExit` 可越过“只关异步 worker”的设计，必须在 PM 绑定中独立处理。

另外扫描同目录 `.cpp/.hpp/.h`：`kern_xepm.cpp` 还有两个 xpApply 分配及两个 enter，已在 JSON 的 `outside_primary_file_scan` 中显式列出，未混入主文件计数。`xePmInstall:216` 在缺 `-ngreenpm` 和 numeric `ngreenpm` 时提前返回；当前这两项都没有。传感器 sysctl 仍注册，不代表 profile 后台任务运行。

## 可复核文件与用法

- `worker-coverage-B366.json`：机器可读完整结果；`function_graph` 是词法层的本地调用图。
- `worker_annotations.json`：人工审阅的门槛、锁/域/生命周期和原生边界，不混作自动推断结果。
- `inventory.py`：无需第三方库；去除注释/字符串后枚举并平衡 API 参数、lambda 和函数范围。所有 API 点必须有归属；固定输入变更即拒绝。
- `verify_inventory.py` / `verification.json`：注释/字符串误匹配、转义、多行 lambda 参数、所在函数、输入身份拒绝、输出复现和当前禁用分支区分的验证。

```sh
python3 '/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/worker-pm-repair-20261103/inventory/inventory.py' --check
python3 '/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/worker-pm-repair-20261103/inventory/verify_inventory.py'
```

## 明确边界

词法闭包会保留未成立分支，不做完整 C++ 预处理、native pointer 或虚表求解；header 内联、SDK 方法、日志、property、最后一次 release 的锁和析构行为不能靠本地直接调用表排除。`accelerator_plus_0x88_dependency_proven_absent` 对每项都保持 false，禁止仅据“没直接写这个锁”就安排在持锁状态下同步排空。

归档参数可证明特定源码分支在该配置中不成立，但不代表本轮实时机器已核验，也不证明 failed sleep 当时的 pending/running 集合。没有把有限启动任务按年龄视为完成，没有把原生 timer 停止等同于自定义任务排空，没有提供新的断电/恢复就绪证明。

下一步真正需要的工程产物是：以本表区分适用任务，针对实际 WillSleep 链给出有锁序依据的关准入/排空绑定，覆盖同步 AUX/display 恢复旁路，并在首次 GPU 提交前维持 GGTT 安全。现有“单所有者 v71”实现仍不能独自代表这些条件已满足。
