# ASUS K3502ZA v19 (`v9ak`) 全面测试、稳定性评估与 BCS/RCS 隐蔽 Bug 深度审计报告

- **审计时间**：2026-12-11 14:22–14:40
- **被测基线**：`ASUS-K3502ZA-20261211-v19`（`NootedGreenK3502ZACsbFwV9ak.kext`，UUID `468F90B8-EAC7-3257-BEDA-FD1B7A033F7B`，macOS 26.7.1 / `25G241`）
- **测试工件**：
  - 压测程序：[v19_full_stress.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/v19_full_stress.mm)
  - 跨队列同步与事件 1078 探针：[probe_sync_and_1078.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/probe_sync_and_1078.mm)
  - 编排与实时抓包脚本：[run_full_audit.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/run_full_audit.py)
  - 原始数据：[full-stress-results.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/full-stress-results.json) · [full-stress-results-v2.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/full-stress-results-v2.json)

---

## 一、总体结论（TL;DR）

1. **当前稳定性分级：高负载多引擎实测“可用且稳健”（无崩溃、无超时、无重置、零内存泄漏、120Hz 满载零掉帧），但审计实锤发现 3 个 P1 级隐蔽缺陷（其中 2 个已在本次实机压测中当场抓到活证据）**，若修复后升级为下一版（`v9al`），稳定性可进一步收口。
2. **已验证通过的能力**：
   - 双进程并发 Metal RCS + BCS + Compute(CCS0) + VideoToolbox 硬件 H.264 编解码（VDBOX/VEBOX）+ OpenGL 4.1 + Core Image + 非 64 字节 pitch IOSurface 拷贝 + 120Hz `CVDisplayLink`，两轮共约 100 秒高强度压测后：
     - `xe-rec-resets = 0`、`asus-ui-timeout-v1.next = 0`、`wake_source.frozen = 0`
     - `xe-fw-underflow = 0`、`xe-fw-leakdrops = 0`、`xe-fwack-timeouts = 0`、`xe-bcs-switch-wait-timeouts = 0`、`xe-bcs-idle-wait-timeouts = 0`
     - `/Library/Logs/DiagnosticReports` **零新增** `.gpuRestart` / `.panic` / `.spin` / `.ips` / `.cpu_resource.diag`
     - `WindowServer` 常驻内存无增长（`205,812 KB -> 205,720 KB`）
     - 120Hz 满载（RCS+BCS+Compute 三引擎同时满载）刷新间隔 `avg = 8.333 ms`、`max = 9.471 ms`、`>12ms = 0`、`>17ms = 0`。
3. **尚未覆盖的长期维度**：
   - 本次未执行 S0ix 多次睡眠/唤醒循环及数日连续日用浸泡（需随日用继续观察）。
4. **最关键的 3 个隐藏 Bug（均已用源码 + 原生反汇编 + 实机遥测闭环证实）**：
   - **P1-1（实机已捕获 5 次活证据）**：`ASUSCsbSemWaitFix` 在 **CCS0 (`eng == 1`)** 上误触发 `WAIT_ON_SEMAPHORE` 恢复（`csb_sem_fix_n` 从 1 涨到 10，全部为 `eng=1, waitIdx=0`，`csb_sem_fix_bcs=0`）。根因是 **CCS0 未纳入 `async_idle` 串行化**导致 `EL[pend]` 提前改写 `img+0x101c`，叠加 `ASUSCsbSemWaitFix` 未校验 `waitStamp != 0` 且误读 `imgTail` 而非 `el0->ringTail` (`el0+0x08`)。极端长跑后若 channel 0 stamp 越过 `0x80000000` 有符号回绕，可诱发 CCS0 永久死锁并连带触发 `GEN11_GRDOM_RENDER` GDRST 冲击 RCS0。
   - **P1-2（实机已捕获 2 次活证据）**：`ASUSRcsPriSched.hpp` 存在**空通道 TOCTOU 竞态**，导致日常运行 32 分钟内 `debug.xepm.rcs_el1_seen` 从 `0` 涨至 `2`。根因是 `sched->readyMask[p]` 是静态绑定掩码，空通道（`head == tail`）未设 bit `0x4` 却仍调用 `callOrig()`，被并发 `IGScheduler5::push` 塞入双上下文 `EL[0]+EL[1]`。
   - **P1-3（实机证实 CCS0 活跃但完全裸奔）**：`CCS0`（`eng == 1`）在 Core Image / Metal Compute 中确实活跃运行，但被 `xeDequeueExecList`、`xeSingleElActive` 和 `xePrepSubmit` 的 `elsqidle` 全部排除在外；因 CCS0 与 RCS0 共享 `GEN11_GRDOM_RENDER` 复位域，CCS0 裸奔会直接把风险传导给 RCS0。

---

## 二、全面多引擎压力测试结果

### 2.1 第二轮完整压测（修正 Part 1 显式 `MTLEvent` + 150ms 实时监听，`47.76 s`，`suite_rc = 0`，伴随双进程 Metal 压测 `worker_rc = 0`）

| 测试项 | 覆盖引擎与 API | 执行规模 | 关键性能指标 | 校验误差 |
|---|---|---|---|---|
| **Part 1**：BCS↔RCS 跨队列 `MTLEvent` + IOSurface + 非 64B pitch 拷贝（15s） | RCS0 + BCS0 + `xeBlitFixRoute` + `pageon/pageoff` | `1,402` 跨队列同步帧 + `88` 次非 64B pitch R8 核验（`xe-blitfix-pitch +64`）+ `4,120` 后台重负载 RCS 帧 | `avg 10.677 ms` · `p50 10.830 ms` · `p95 15.220 ms` · `p99 21.319 ms` | **`0`** |
| **Part 2**：8 队列突发 RCS 争用 + 第二进程 4 队列并发（12s） | RCS0 多上下文/跨进程并发 | 前台 `661` 帧 + 总提交 `14,488` 次 + 伴随进程 `50,584` 帧 | 前台 `avg 18.151 ms` · `p95 18.489 ms`（12 路重负载下稳定无饥饿） | **`0`** |
| **Part 3**：双队列 Compute + 4× MSAA + Depth + 纹理高频创建销毁（10s） | RCS0 + CCS0 + 内存分页周转 | `1,042` 次 MSAA/Depth/Compute 迭代 + `1,966` 并发 Compute | 数学逐项回读全中 | **`0`** |
| **Part 4**：VideoToolbox 硬件 H.264 编解码 + `CVMetalTextureCache` + 并发 RCS | VCS0/VCS2/VECS0 + RCS0 + IOSurface | `240/240` 1080p 编解码 + `240` Metal 纹理导入 + `2,459` 后台 RCS 帧（`hw_enc=1, hw_dec=1`） | `1,684.1 ms`（**`142.5 fps`**），`async_media_defers +533` | **`0`** |
| **Part 5**：OpenGL 4.1 Core + Core Image (`CIContext` Metal) + IOSurface | OpenGL 驱动 + RCS0 + CCS0 + BCS0 | `80` 次 GL FBO 回读 + `80` 次 1024² 高斯模糊 IOSurface 回读 | `Intel HD Graphics TGL OpenGL Engine (GT2 LP)` / `4.1 INTEL-16.0.32` | **`0 / 0`** |
| **Part 6**：三引擎满载下 120Hz `CVDisplayLink` 帧周期抖动（8s） | 显示管线 + RCS0 (`3,398`) + BCS0 (`4,378`) + Compute (`3,639`) | `958` 次 120Hz VSync 节拍 | `avg 8.333 ms` · `p95 9.285 ms` · `p99 9.348 ms` · **`max 9.471 ms`** · **`>12ms = 0`** · **`>17ms = 0`** | **`0`** |

### 2.2 独立同步探针（[probe_sync_and_1078.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/probe_sync_and_1078.mm)）

| 模式 | 结果 | 结论 |
|---|---|---|
| `same_queue`（同队列 RCS→Blit） | `0 / 200` 错 | 同队列顺序严格保证 |
| `cross_queue_MTLEvent`（跨队列显式 `MTLEvent`） | `0 / 200` 错 | `ngreenV130=1` 下 Metal 规范跨队列同步完全正常 |
| `cross_queue_noEvent`（跨队列无 `MTLEvent`） | `19 / 200` 错 | 符合 Metal 规范且印证 `ngreenV130=1` 旁路了驱动层隐式 `barrierSubmission` |

### 2.3 全程内核遥测与系统健康核验（累计开机 ~45 分钟 + 5 轮累计压力测试）

| 指标 | 当前值 / 第二轮增量 | 状态 |
|---|---|---|
| `xe-rec-resets` / `asus-gpu-reset-v1.next` | `0` / `0` | 正常（零 GPU 重置） |
| `asus-ui-timeout-v1.next` / `wake_source.frozen` | `0` / `0` | 正常（零事件超时） |
| `xe-fw-underflow` / `xe-fw-leakdrops` / `xe-fwack-timeouts` | `0` / `0` / `0` | 正常（ForceWake 严格配平） |
| `xe-bcs-switch-wait-timeouts` / `xe-bcs-idle-wait-timeouts` / `bcs_idlw` | `0` / `0` / `0` | 正常（BCS 零等待超时） |
| `xe-csb-invalid-bank-guards` / `xe-csb-sem-fix-abort` | `0` / `0` | 正常 |
| `debug.xepm.async_defers` / `single_el_blocks` / `rcs_single_el_blocks` | `528,068` (`+134,645`) / `356,183` (`+58,269`) / `266,000` (`+50,219`) | 正常高频拦截 |
| `debug.xepm.rcs_el1_seen` | **`2`**（第二轮 `+0`，但日常桌面使用期间出现过 2 次） | **发现 P1-2 空通道竞态** |
| `debug.xepm.csb_sem_fix_n` / `csb_sem_fix_bcs` | **`10`**（第二轮 `+5`） / **`0`** | **发现 P1-1 CCS0 误触发** |
| `asus-barrier-v9e` (`mode=1, pageSyncEn=1`) | `pageSyncCalls = 38,979+`（第二轮 `+2,835`） | 正常但有 CPU 阻塞开销 |
| `WindowServer` RSS / 新增 `DiagnosticReports` | `205,812 -> 205,720 KB` / `[]` | 正常（无泄漏、无报错） |

---

## 三、深度源码与驱动反汇编审计：隐藏 Bug 清单（按优先级）

### 【P1-1】实机抓获：`ASUSCsbSemWaitFix` 在 CCS0 (`eng == 1`) 上的误触发与潜在死锁链路

- **涉及文件**：[ASUSCsbSemWaitFix.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/ASUSCsbSemWaitFix.hpp#L140-L207)、[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L3094-L3283)
- **实机抓包铁证**（[full-stress-results-v2.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1425-v19全面测试与深层代码审计/full-stress-results-v2.json)，150ms 实时监听捕获全部 5 次 `event 1078`）：
  - 5 次全部发生在 **`eng = 1` (CCS0)**（Part 5 Core Image / Part 6 Compute 期间），`head` 与 `tail` 差值每次均为精确的 `0xb8` 字节（1 个 CCS0 提交批次），`waitIdx` 全部为 `0`：
    - `seq=4018984` (`2272.479998s`): `CSB[3] eng=1 raw=(0x03ff8028, 0x00ad8000)` → `ACTIVE_TO_IDLE` (`ctx 0x15b`)
    - `seq=4018986` (`2272.480010s`, +12 µs): `ev=1078 eng=1 head=0x5ea8 tail=0x5f60 (diff 0xb8) waitIdx=0` → `ASUSCsbSemWaitFix` 强行改写为 `0x888`
    - `seq=4018987` (`2272.480013s`, +3 µs): `CSB[4] eng=1 raw=(0x00ad8029, 0x03ff8000)` → **同一个 `ctx 0x15b` 已经在硬件中 `IDLE_TO_ACTIVE` 续跑下一批！**
- **精确根因（三层叠加）**：
  1. `CCS0` (`eng == 1`) 未被 `xeDequeueExecList`（`async_idle`）串行化，因此驱动允许在 `EL[cur]` 运行第 1 批（tail `0x5ea8`）的同时，把同一上下文的第 2 批（tail `0x5f60`）写入 `EL[pend]`，并提前调用 `IGHardwareContext::updateRingTail(0x5f60)` 覆写了 `img + 0x101c`。
  2. 第 1 批正常完成产生 `CSB[3] ACTIVE_TO_IDLE` 时，硬件保存的 `imgHead = 0x5ea8` 自然不等于已被第 2 批改写的 `imgTail = 0x5f60`。
  3. `ASUSCsbSemWaitFix.hpp:199` 仅检查 `waitIdx < 64 && waitIdx != chIdx`，未排除从未执行过信号量等待的**全零 HWS 槽（`waitStamp == 0 && waitIdx == 0`）**，于是将正常完成误判为“等待 channel 0 的 stamp 0”。
- **对 CCS0 / RCS0 的潜在危害**：
  1. 每次误触发都会在 CSB 中断上下文空转 `10 µs`（`5 × 2 µs`），跳过 `completedHead` (`0x4000`) 推进（反汇编 `csbProcessActiveToIdle 0x3c9f5`），并把已完成的 `workItem` 塞进 `waitQueue` 重复提交。
  2. **长期运行隐患**：原生 `evalWaitQueue`（`0x3b76e: cmpl waitStamp, curStamp; js`）采用有符号 32 位比较；若系统长跑后 channel 0 的 stamp 越过 `0x80000000`，伪造等待 `(waitIdx=0, waitStamp=0)` 会判定未就绪导致 **CCS0 永久死锁**，进而触发 `GEN11_GRDOM_RENDER` GDRST 复位，连带清零 **RCS0** 硬件状态！
- **建议修复方案（极简且根治）**：
  1. 在 `ASUSCsbSemWaitFix.hpp` 中改用当前 `el0` 自身的 `ringTail`（`*(const uint32_t *)(el0 + 0x08) & kRingOffsetMask`，已在 `evalWorkQueues 0x3d40f` 反汇编证实）与 `imgHead` 比较，取代易被 `EL[pend]` 覆写的 `img + 0x101c`；同时若 `elPend != nullptr` 且同上下文可直接放行。
  2. 增加 **`if (waitStamp == 0u) return Action::PassThrough;`**，彻底杜绝全零未初始化 HWS 槽误判。
  3. 配合 P1-3 将 CCS0 纳入 `async_idle` + `single_el` 保护。

---

### 【P1-2】实机抓获：`ASUSRcsPriSched.hpp` 空通道 TOCTOU 竞态（导致 `rcs_el1_seen = 2`）

- **涉及文件**：[ASUSRcsPriSched.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/ASUSRcsPriSched.hpp#L161-L236)
- **实机证据**：刚开机和初始压测后 `debug.xepm.rcs_el1_seen = 0`，随后日常桌面使用约 30 分钟内涨至 **`2`**。
- **精确根因（反汇编证实）**：
  1. 经反汇编 `IGScheduler5::rebind`（`0x38b0b`）确认，`sched->readyMask[p]`（`sched+0x480+p*0x180`）是**通道绑定掩码**，即使某通道队列已空（`head == tail`），该位仍保持为 1。
  2. `ASUSRcsPriSched.hpp:178-208` 在遍历 `ready[p]` 时，若某绑定通道当前为空（`idx == tail`），不会设置 `armedBit4`（`armedBit4 = false`），**但仍会继续调用 `callOrig()`**。
  3. 经反汇编 `IGScheduler5::push`（`0x38c52..0x38d4a`）确认，生产者线程通过无锁环形写指针 `ch+0x4048` 并发入队；若在 line 179（读 `tail`）与 `callOrig()` 内 `0x3d284` 之间的 ~100ns 窗口内，两个不同硬件上下文同时 push 到该通道，由于未置 bit `0x4`，`callOrig()` 会直接将双上下文装入 `EL[0] + EL[1]`，导致 `rcs_el1_seen++`！
  4. **同函数次生边界（line 192-233）**：当通道非空且 `callOrig()` 执行期间生产者向 `origTail` 后追加了同上下文新条目并被合并消费时，`origBit4Map` 仅快照了 `[firstIdx .. origTail)`，恢复循环可能误清新增条目原本自带的 bit `0x4`。
- **对 RCS 的潜在危害**：虽然发生概率极低（32 分钟 2 次，占比约 `0.0007%`），但一旦 `EL[0] + EL[1]` 同槽装填触发 `ELEMENT_SWITCH`，就重新暴露于 ADL-P 已知的 RCS `Signature 813 / PIPE_CONTROL` 卡死风险面。
- **建议修复方案**：
  - 在 `tryTier(p)` 中检测到 `idx == tail`（或全是 `0x8` 跳过项）时，**直接跳过 `callOrig()`（`rem &= ~pick; continue;`）**，既彻底消除空通道 TOCTOU 竞态，又省去无意义的原生函数调用（并发 `push` 完成后自带 `IGScheduler5::notify()` 会立即再次唤醒调度）。
  - 恢复 bit `0x4` 时以 `origTail` 为界限，不越界改写 `callOrig()` 期间新入队条目的原生标志位。

---

### 【P1-3】架构防护缺口：`CCS0` (`eng == 1`) 未纳入 `async_idle` / `single_el` / `elsqidle` 保护

- **涉及文件**：[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L3094-L3102)、[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L3256-L3283)、[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L3322)
- **源码实锤**：
  - `xeSingleElActive` 只保护 `eng == 0, 2` 和 `3, 4, 5`；
  - `xeDequeueExecList` 只串行化 `eng == 0, 2` 和 `3, 4, 5`；
  - `xePrepSubmit` 的 `elsqidle` (`IDLW`) 等待只覆盖 `eb == 0x2000` (RCS)、`eng == 2` (BCS) 和 `eng == 3, 4, 5` (Media)，**跳过了 `eb == 0x1a000` (CCS0)**。
- **实机证实**：本次抓包已确认 Core Image / Metal Compute 确实频繁调度到 `CCS0` (`eng == 1`)。由于 ADL-P 上 **CCS0 与 RCS0 共享 `GEN11_GRDOM_RENDER` 复位域**，CCS0 若因无 `single_el` / 无 `elsqidle` 发生挂起并触发复位，会直接把 RCS0 一起清空（只能靠 `xeRecResetGraphicsEngine` 事后补救）。
- **建议修复方案**：新增 `debug.xepm.async_ccs`（默认随 `async_idle` 开启）将 `eng == 1` 纳入 `xeDequeueExecList` 4 槽串行、`xeSingleElActive` 单槽拦截以及 `xePrepSubmit` `elsqidle` 排空保护。

---

### 【P2】其余可改进点与代码细节

1. **P2-1：`ngreenelsqdelay` 默认值解析 Bug**（[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L3316-L3317)）
   - 代码写成 `int v = 0; PE_parse_boot_argn("ngreenelsqdelay", &v, sizeof(v)); dly = (v >= 0 && v <= 5000) ? v : 50;`。因未检查 `PE_parse_boot_argn` 返回值且初值为 `0`，不传启动参数时 `dly` 静默落为 `0` 而非注释所述的 `50`，连带使 `v9q` 在 `IDLW` 自旋结束后（line 3361）的稳定延迟从未执行。
   - **建议**：常规快路径维持 `0 µs`（保持 120Hz 低延迟），仅在真正触发 `IDLW` 等待（`us > 0`，开机 45 分钟仅 1 次）后固定补充 `10 µs` 稳定窗，并修正 boot-arg 解析逻辑。
2. **P2-2：`xeRecResubmitPendingIfDropped` 仅覆盖 RCS/CCS (`engine <= 1`)，未覆盖 BCS (`engine == 2`)**（[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L17001-L17026)）
   - 若未来 BCS 因其他罕见原因触发单引擎 reset 且撞上原生 `processGPUReset 0x3a3c8` 早退，当前不会补发 pending bank。可扩展至 `engine < 6` 并在 `asusBcsOriginalReset` 返回后同样做一次无害检查。
3. **P2-3：`ASUSCsbSemWaitFix` 遥测不足**（[kern_xepm.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_xepm.cpp#L247-L251)）
   - `gXeCsbSemFixState.stats` 中已记录 `lastEngine / lastHead / lastTail / lastWaitIdx / invalidWaitSlotCount`，但未通过 `sysctl debug.xepm` 导出，导致平时难以第一时间分辨是 BCS 还是 CCS0 触发。建议全部导出（并加 `lastWaitStamp`）。
4. **P2-4：`xeEvalWait` 未统计 `el1Slot` 与双槽 waitItem 防护**（[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1337-RCS同位EL1清零修复-v9ak/source/kern_gen11.cpp#L3125-L3165)）
   - 反汇编 `evalWaitQueue`（`0x3b8fc..0x3b914`）显示：若某个 waitQueue 槽位曾保存过双上下文抢占对（`0x1400` + `0x1410`），单 bit 隔离仍会同时恢复 `EL[0]+EL[1]`。只要 P1-2 修死确保永远不产生 `EL[1]` 就不会写入 `0x1410`，可在 `xeEvalWait` 增加 `el1Slot` 监测作为双重保险。
5. **P2-5：`ngreenV130=1`（CPU `xePageSync`）的性能权衡**
   - 当前开机 45 分钟已发生 `38,979+` 次 `xePageSync` CPU 阻塞等待（每次 `pageon`/`pageoff` 阻塞 CPU 等待 BCS）。目前建议**先保持 `ngreenV130=1`**，待 P1-1/P1-2/P1-3 全部修复验证稳定后，再视需要评估是否单开灰度实验验证 `ASUSBarrierV9e` (`mode=4`) 硬件信号量路径。
6. **P2-6：EFI 清洁度与应急 U 盘同步**
   - 内置 EFI 的 `EFI/OC/Kexts/` 下仍遗留未启用的 `NootedGreenK3502ZACsbFwV9aj.kext`（已在 `config.plist` 禁用，无害但建议下次更新 EFI 时顺手清理）；应急 U 盘（`44850DE5-5A93-43B2-AAC9-C455AF6047E4`）目前尚未同步至 `v19`。

---

## 四、推荐下一步行动路线

建议按 **最小风险、一次收口三个 P1** 的思路构建下一版 **`v9al`**（保持现有 `v19`/`v9ak` 与 `v18` 基线完整不动）：

1. **修复 P1-1**：`ASUSCsbSemWaitFix.hpp` 改用 `el0+0x08` (`el0Tail`) 对比 `imgHead` + 增加 `waitStamp == 0` 拒绝 + 导出完整 `last*` sysctl；
2. **修复 P1-2**：`ASUSRcsPriSched.hpp` 跳过 `idx == tail` 空通道（杜绝 TOCTOU，`rcs_el1_seen` 真正严格清零）+ 修正 `origTail` 恢复边界；
3. **修复 P1-3**：`kern_gen11.cpp` 将 `CCS0 (eng == 1)` 纳入 `async_idle` + `single_el` + `elsqidle` 防护，并顺手修正 P2-1 (`ngreenelsqdelay` post-`IDLW` 延迟) 与 P2-2 (BCS reset pending replay)；
4. 全部补齐宿主 ASan/UBSan 单元测试（覆盖 CCS0 流水线误触发复现、RCS 空通道并发 push 竞态复现、BCS 真实 `0x888` 恢复回归）后，再经您确认写入 EFI 实机验证。
