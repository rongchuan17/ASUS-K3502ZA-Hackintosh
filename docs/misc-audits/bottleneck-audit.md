# Step 2: 多维度系统级性能与调度瓶颈审计（只读实测与源码核证）

- **实机状态（2026-12-15 14:15）**：macOS 26.7.1 (25G241)，`NootedGreen v9be2` (`F38D7AF9-ACA9-3F70-8AF6-497AB42EAB39`)，`/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib` (`cb923440...`, v4.17)，`No assertions` / `No kernel assertions`，本开机周期（54 min）无新增 `.gpuRestart` 或 `WindowServer` watchdog。
- **空载与桌面基线**：完全静置时 `Temp = 48 °C`、`Pkg = 1.90 W`、`IA = 1.07 W`、`GT = 0.35 W`；15 秒桌面轻活动期 `sysctl debug.xepm` 增量显示 `async_defers = 20.31/s`、`single_el_blocks = 27.30/s`、`rcs_single_el_blocks = 16.38/s`、`fw_grace_hits = 23.31/s`。

## 四大维度瓶颈量化定位

| 维度 | 实测现象与计数器证据 | 源码/汇编根因 | `v9bf` / `v4.29` 处理策略 |
|---|---|---|---|
| **1. 并发与队列排队** | 开机 54 min 累计 `xe-async-defers = 767,328`、`xe-single-el-blocks = 1,066,706`、`xe-rcs-single-el-blocks = 637,905`、`xe-rcs-q-empty-probes = 17,259,005`（空探针占选道 96.4%）；多队列下 `v4.17` 触发 25 ms `mq_pace` 超时 | ① `xeDequeueExecList` 对任一硬件槽非空即延后；② `v4.17` 缺少 `v4.23` 提前完成回调与 `v4.24` 唤醒修复、以及 `v4.28` 嵌套提交身份校验与异常退票；③ 4 队列深批（`4×4`）抬高前台 P99 至 20.36 ms | 保留安全单槽防 813，合并 `Wait39b` 减少调度扫描与漏选；构建 `v4.29` 集成 `v4.23`+`v4.24`+`v4.28` 并优化 `[cb status]` 热路径（`SEL` 缓存 + 避免 `@try` 额外开销） |
| **2. 调度与重置路径** | `125` 次 CCS 28 超时均因 `getActiveContexts()` 仅查 `slots[curBank][0..1]` 返回空；`reset.json` 证实 `xeRecResubmitPendingIfDropped` 正常翻页后重复提交（`own_extra_call: true`） | `processGPUReset` 已翻页清除 `0x1c3c` 后，外层钩子误判其早退再次强行 `submitExecList(0x80)`；`eventTimeout` 返回 `NULL` 后 `waitQueue`/`workQueues` 滞留无通知 | 修复 `xeRecResubmitPendingIfDropped` 前后翻页判定；合入 `Lab1`+`Wait39b`+`CCS40`+`Cross41`+`TaskLink43`；新增 `ASUSStrandedChannelDiag` 对已满足等待/未消费工作队列做只读诊断与原生 `notify()` 唤醒 |
| **3. 功耗与温控墙** | 静置仅 1.9 W / 48 °C，而 Codex 常显桌面活动下 `Pkg` 飙升至 19–24 W、温度顶到 92–97 °C；累计 `xe-fw-hold-render-ms = 2,027,410 ms`（33.8 min / 54 min）、`xe-fw-hold-blitter-ms = 1,207,887 ms` | `Gen11::wrapSetGTFrequencyMMIO`（`kern_gen11.cpp:11681`）将所有 RCS 频率请求硬锁死为 **1500 MHz（满血 RP0）**；同时 `fw_grace_ms = 15 ms` 长于 120 Hz 帧周期（8.33 ms），连续 UI 绘制下 Render 域长期不进 RC6 | 在 `v9bf` 引入 `ASUSGtFreqPolicy`：**按近期引擎提交率/活跃度自适应调节 GT 最低频率下限**（轻载 600 MHz → 中载 950 MHz → 重载 1500 MHz 满血释放），暴露 `sysctl debug.xepm.gt_adaptive`（默认 1）与 `gt_min_mhz`（运行时可调，`ngreengtfreq=1500` 可一键还原） |
| **4. 120 Hz 呈现链路** | 重载 749/814 帧已提前完成探针 GPU 工作却仍晚于目标呈现 15–54 ms；轻载窄窗口出现 8.3/25 ms 长短帧交替 | 合成器/WindowServer 在高 RCS 提交频次（240–344/s）下受 Render 域 1500 MHz 热积累降频与多队列回调拖尾影响 | 降低热态功率密度（自适应 GT 频率 + 可调 `fw_grace_ms`）+ `v4.29` 提前释放多队列在途计数；在 Step 4 实机隔离 A/B 测真实 `[cb status]`、多队列吞吐与 120 Hz 呈现分段延迟 |
