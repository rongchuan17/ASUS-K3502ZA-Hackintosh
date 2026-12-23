# ASUS K3502ZA — v20/v9al 八队列长帧根因与 Codex 遗留隐患综合排查报告

- **时间**：2026-12-11 16:25 (+08:00)
- **当前运行基线**：`ASUS-K3502ZA-20261211-v20`（`NootedGreenK3502ZACsbFwV9al.kext`，UUID `D39F9282-4BAF-3A48-B8D7-8B9093E65F24`，`boot_session_uuid = 83308FC3-D455-4B21-8DB8-6EF4DC590458`）
- **排查范围**：
  - **方向 1**：接续 Codex 16:09 断点（`01a25fd3`），对 `20261211-1559-八队列提交到执行分段` 的 `lane1`（`after_io = 99.21%`）与 `lane2`（`inside_before_stamp = 97.31%`）做微秒级时间线还原、驱动反汇编核对及本机实测对照，给出确凿根因结论。
  - **方向 2**：对 Codex 12-10 至 12-11 排查中尚未并入 `v20/v9al` 的 4 项内核源码防御性隐患 + `shutdownStall` 逐项核实源码行号、真实触发面与风险评级。
- **当前健康态复核**（16:20 实测）：`xe-rec-resets=0`、`ui_timeout=0`、`rcs_el1_seen=0`、`csb_sem_fix_n=0`、`xe-fwack-timeouts=0`、`xe-bcs-switch-wait-timeouts=0`、`xe-bcs-idle-wait-timeouts=0`、`async_ccs=1`（`async_ccs_defers=13369`）。

---

## 一、核心结论一览

1. **方向 1（八队列 P99 100–213 ms 长帧）已定位闭环：非驱动 Bug、非 BCS/RCS 卡死复发，而是“重度外部桌面客户端（Codex Electron/Chromium + WindowServer）与 12 条离屏 Tier-2 压测队列在 `high_pri_credits=16` vs Tier-2 `maxCredits=2`（8:1）+ `rcs_single_el=1` 下的资源/优先级争用 + `IOWorkLoop` 门控串行化”。**
   - 同步揭开 Codex 16:09 留下的最大谜团——为何 `peer_span` 仅占 `0.30–0.35%`：因为 `MTLStorageModePrivate` 且无 `PIPE_CONTROL` 屏障时，TGL Metal 驱动记录的 `GPUEndTime - GPUStartTime ≈ 4.6 µs` 只是命令流解析时间，真实像素管线执行长达 **`0.375–0.495 ms`/批**（由 `calib.mm` 19.2 MHz 硬件计数器与 `lane2` 帧 6 批间 `dt` 双重证实）。
   - **不应放开 `rcs_single_el=1`**，也**不应在没有桌面拖动 A/B 验收前贸然调低 `high_pri_credits=16`**（该参数保护 120 Hz WindowServer 流畅度，且已支持 `sysctl -w debug.xepm.high_pri_credits=...` 运行态热调）。
2. **方向 2（Codex 遗留 5 项）核实结果**：
   - **`shutdownStall` 已关闭（非 GPU）**：`spindump -i` 证明 `IntelAccelerator` 全程空闲（`<0.001 s` CPU）。
   - **其余 4 项内核源码防御性隐患在 `v9al` 中确未合并**（均属低频/异常路径的防御性加固，日常正常运行时零触发、不影响当前 `v20` 稳定性）：
     - **P2（3 项）**：`xeCsStateWorker` 跨回调裸指针生命周期（Codex 已有 ASan/UBSan/TSan 6 线程验证补丁 `lifetime.diff`）；`xeRecResetGraphicsEngine`（及 `v9al` 新增的 `asusBcsOriginalReset`）在确认真实 `GDRST` 前调用 `xeRecResubmitPendingIfDropped` 并覆盖 `ownAfterOrig`；`startGraphicsEngine` 专用 ForceWake ACK 超时后无条件执行非 masked RMW（`0x9524`）。
     - **P3（1 项）**：`ASUSGpuResetDiag::snapStreamer` `valid` 置位条件、`xe-ccs-switch-wait-timeouts` 缺失计数、`xeRbWriteStamp` 返回配对事件 `1033`。
3. **总体建议**：
   - **日常使用可直接留在 `v20` (`v9al`)**（零紧急缺陷，10 套基线哈希全绿）。
   - 若追求**代码层零防御性欠账**，可择机仅合并方向 2 的 4 项纯防御性补丁作为 **`v9am`**（不改调度策略、不碰 `rcs_single_el`），经主机单测与确认后再决定是否上机。

---

## 二、方向 1：v20/v9al 八队列 P99 百毫秒长帧根因闭环

### 2.1 破解核心测量陷阱：`peer_span = 0.35%` 为何被低估约 100 倍

Codex 在 16:09 困惑于：`lane1` 帧 81 的 `after_io` 等待了 `203.09 ms`，期间执行了 56 个 peer 批次，但所有 peer 的 `GPUEndTime - GPUStartTime` 之和只有 `0.28 ms`（占 `0.14%`）。

对照 `calib.mm`（[counter-calibration.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1559-八队列提交到执行分段/counter-calibration.txt)）与 `lane2` 帧 6（无外部中断的纯稳态帧）的微秒级 `GPUStartTime` 序列，真相完全清晰：

1. `calib.mm` 使用 `MTLStorageModeShared` 并在绘制前后插入带 `barrier:YES` 的 `sampleCountersInBuffer`（触发 `PIPE_CONTROL` 管线冲刷）：
   - 1 次 `fs_heavy`（512×512，48 轮迭代）：`GPUEndTime - GPUStartTime = 0.371–0.419 ms`，硬件时间戳差 `7,085 ticks`（`19.2 MHz` 折合 `0.369 ms`）；
   - 24 次 `fs_heavy`：`8.737 ms`，硬件时间戳差 `167,697 ticks`（折合 `8.734 ms`）。
2. `timing.mm` / `v19_full_stress.mm` 使用 `MTLStorageModePrivate` 且无 `PIPE_CONTROL` 屏障：
   - 单个批次的 `GPUEndTime - GPUStartTime` 中位数仅为 **`0.0046 ms`（4.6 µs）**（只量到命令流 CS 前端解析完 batch 的时间）；
   - 但观察 `lane2` 帧 6（`total = 19.88 ms`，`peers = 50`，**0 个 >1 ms 空洞**）相邻批次的 `GPUStartTime` 差值 `dt`：
     - 连续 `wk`（`fs_heavy`）之间：`dt = 0.494 / 0.495 / 0.496 ms`；
     - `bg` 突发 3 批（第 0 批 `fs_heavy` → 第 1 批 `fs_solid` → 第 2 批 `fs_solid`）：`dt = 0.496 ms → 0.035 ms → 0.067 ms`（上下文切换）；
     - 50 个 peer 批次累计消耗 **`19.55 ms`（100% 真实 GPU 着色器与上下文切换时间）**。

因此，**静置同温（92°C）下 8 队列 + 4 队列 worker 的 `19.1–21.6 ms` P99 是 12 条队列轮转一圈的纯物理执行底噪，并非调度开销。**

### 2.2 `lane1`（24 帧，`after_io = 99.21%`）：量化 `16 ms / 32 ms / 48 ms` 锁死峰的来源

对 `lane1` 与 `lane2` 全程所有 peer（`background.csv` + `worker.csv`）的相邻 `GPUStartTime` 间隔做直方图统计，出现极其尖锐的**谐波峰**（峰间几乎为零密度低谷）：

| 间隔区间 | `lane1` 次数 | `lane2` 次数 | 物理对应 |
|---|---:|---:|---|
| `2–6 ms` | 581 | 664 | 常规单帧短抢占 / 批间切换 |
| `12–14 ms`（低谷） | **3** | **1** | 峰间断层 |
| **`14–20 ms`（1× 主峰）** | **623** | **464** | **约 `15–17 ms` 整窗 Tier-2 静默** |
| `26–30 ms`（低谷） | 14 | 19 | 峰间断层 |
| **`30–34 ms`（2× 次峰）** | **97** | **65** | **连续 2 个 `~16 ms` 静默合并** |
| `38–44 ms`（低谷） | 3 | 1 | 峰间断层 |
| **`46–52 ms`（3× 峰）** | **8** | 0 | **连续 3 个 `~16 ms` 静默合并** |

逐帧剖解 `lane1` 帧 298（`wait = 111.65 ms`，`peers = 52`）的微秒时间线：

```text
+  0.008 -> +  0.819 ms : wk:3 结束
  [GAP 15.18 ms]
+ 16.003 -> + 18.183 ms : bg:4 (3批) + wk:2 (4批)  [恰好 2 条 Tier-2 通道 = maxCredits(2)]
  [GAP 15.04 ms]
+ 33.219 -> + 35.430 ms : bg:2 (3批) + wk:0 (4批)  [恰好 2 条 Tier-2 通道 = maxCredits(2)]
  [GAP 15.73 ms]
+ 51.163 -> + 51.623 ms : bg:1 (3批)               [仅 1 条 Tier-2 通道]
  [GAP 16.89 ms]
+ 68.516 -> + 69.681 ms : wk:1 (4批)               [仅 1 条 Tier-2 通道]
  [GAP 15.81 ms]
+ 85.490 -> + 85.925 ms : bg:6 (3批)               [仅 1 条 Tier-2 通道]
  [GAP 16.89 ms]
+102.818 -> +111.654 ms : wk:3, bg:3, wk:2, bg:5, wk:0, bg:7, wk:1, FG 连续排空（8.8 ms，零空洞！）
```

注意三个关键铁证：
1. **固定周期约 `17.3 ms`（`~58–60 Hz`）**：6 次放行起点依次为 `16.0 → 33.2 → 51.2 → 68.5 → 85.5 → 102.8 ms`（相邻差 `17.2 / 17.9 / 17.4 / 17.0 / 17.3 ms`）；无论 Tier-2 窗口内只跑了 `0.44 ms` 还是 `2.21 ms`，下一轮静默都补齐到 `~17.3 ms` 周期——排除 `IGScheduler5::verifyThrottling` 按上一次运行时间线性比例罚停（反汇编 `0x38746..0x387c7` 证实 `verifyThrottling` 按 `runTime_us * pct / (100 - pct)` 线性缩放，且 `debug.intel.schedEnableThrottleOverride = 0`）。
2. **`probe=0`（探针退出后）与本机实时对照直接锁定外部客户端**：
   - 在 `lane1` 第 28–35 秒（`probe_alive=false`，8 队列探针已退出，仅剩 4 队列 worker + 可见 Codex 窗口），`worker.csv` 仍持续记录到 **15–31 次/秒** 的 `13–24 ms` / `≥24 ms` 静默，worker 吞吐被压至 `842–1127 batches/s`。
   - 本次在**同一台运行 `v20/v9al` 的真机**编译并运行 3 秒独立 4 队列探针（[gap_probe.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1616-长帧根因与Codex遗留隐患综合排查/gap_probe.mm)，Antigravity 可见、无 Codex 窗口）：
     - `n = 7188`（**`2,396 batches/s`，高出 2.4 倍**），`med_dt = 0.405 ms`；
     - `g13_24 = 1`（**0.33 次/秒，低 50–90 倍**），`g24p = 0`，`max = 18.42 ms`。
3. **与 `1543` 同温（92°C）四组数据完全吻合**：
   - `perf-quiet1`（92°C，无桌面）：`p50 = 19.1 ms`，`p99 = 19.9 ms`；
   - `perf-desk1/2`（92°C，118 Hz 移动半透明 HUD 窗，`ws = 50.5–54.9%`）：`p50 = 31.9 ms`，`p99 = 49.1–50.5 ms`；
   - `visible-V1/V2`（92°C，可见 Codex 聊天窗口，`ws = 35–42%`，`Codex Renderer = 15–177% CPU`）：`p50 = 48.5–61.1 ms`，`p99 = 158.5–213.4 ms`。

**综合机制**：
- 反汇编 `IGScheduler5::initPriorityConfig`（`0x3934f..0x39370`）证实苹果原生各优先级额度为：**Tier 0（High / WindowServer）= `4`、Tier 1 = `3`、Tier 2（Normal / 所有普通 Metal 应用）= `2`、Tier 3 = `1`**（Tier 0 : Tier 2 = `2:1`）。
- `v9ag/v9ak/v9al` 在 [ASUSRcsPriSched.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/ASUSRcsPriSched.hpp#L85-L98) 将 `debug.xepm.high_pri_credits` 提升至 **`16`**（Tier 0 : Tier 2 = **`8:1`**），并开启 `rcs_single_el = 1` 禁止 RCS 双上下文 `EL[1]` 拼包以根治 TGL 死机。
- 当 Electron/Chromium 客户端（`Codex (Aperitif)` + `Renderer`）持续以 ~60 Hz 提交重渲染/合成帧时，Tier 0（WindowServer）可连续拿走最多 16 个单执行项轮次，每轮 `resetCredits()` 仅分给全部 Tier-2（12 条压测队列 + Codex Renderer）合计 **2 个额度**（恰好对应帧 298 中每次间隙只放行 1–2 条压测通道！）。要等 12 条 Tier-2 队列轮转一整圈，自然拉长到 5–10 个 `~16 ms` 周期（`80–213 ms`）。
- **这是有意识的桌面优先权衡（保 120 Hz WindowServer 与零死机），不是驱动故障。**

### 2.3 `lane2`（3 帧，`inside_before_stamp = 97.31%`）：提交路径门控与 CPU 争用

`lane2` 共 555 帧中仅 3 帧超过 80 ms（`f104: 140.2 ms / io_pre=138.6 ms`、`f527: 90.9 ms / io_pre=85.6 ms`、`f542: 105.5 ms / io_pre=102.3 ms`），三者具有一致特征：
1. 全部精确落在外部 CPU 突发窗口（`lane2/telemetry.jsonl`：`f104` 处 `ext_cpu = 198.0%` / `Python 64.3%`；`f527`/`f542` 处 `ext_cpu = 236.0%` / `codex 71.4%` + Codex/WindowServer）。
2. 在前台线程停留在 `IOConnectCallMethod -> io_connect_method -> mach_msg2_trap` 等待进入 `submitCommandBuffers` 盖戳期间，GPU 上照常连续执行了 **`97–129` 个 peer 批次**，证明内核并非卡死，而是 `IntelAccelerator` 单 `IOWorkLoop`/`IOCommandGate` 锁在 12 条 Metal 提交线程 + 桌面提交 + `rcs_single_el` 中断回调 + 200%+ 外部 CPU 突发下出现短时排队。
3. 附带观察：`stack1/sample.txt` 中 `libv9mtlinitfix.dylib` 的 `hook_renderEncDesc` 偶发走到 `is_live_disabled_slow -> getenv/access`（共 5 次 `access` 采样、2 次 `getenv` 采样），占比 `<0.2%`，不是百毫秒长帧原因，仅属用户态微优化余地。

---

## 三、方向 2：Codex 遗留 5 项隐患在 `v20` (`v9al`) 的逐项核实

对照 [v9al 源码 kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp)、[ASUSGpuResetDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/ASUSGpuResetDiag.hpp) 及 Codex 两个未合并补丁（[lifetime.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-0109-异步图形诊断生命周期复核/lifetime.diff)、[kernel-changes.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261210-2001-v9af显卡驱动交叉复核/kernel-changes.diff)），逐项核实如下：

| # | 隐患项 | `v20/v9al` 源码实核位置 | 当前状态 | 实际风险评级与触发前提 | 建议处置 |
|---|---|---|---|---|---|
| 1 | `xeCsStateWorker` 跨回调解引用 `gCs5Obj[8]` / `gAccelObj` 裸指针 | [kern_gen11.cpp:2406-2450](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L2406-L2450)、`L2615` | **仍未合并** | **P2（防御性 UAF/数据竞争）**：开机后每 2 s 持续 10 分钟（`tick < 2400`）直接解引用未 retain/未注销的裸指针。正常桌面不卸载显卡驱动不会触发，但属于真实生命周期违规。Codex 的 `lifetime.diff`（在活回调内拷贝标量快照）已通过 ASan/UBSan/TSan 6 线程×60 万次验证。另附核 `xeFwIdleWorker` 的 `gFwAccel`（[L15024](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L15024)），生命周期绑定全局唯一 `IntelAccelerator`，非卸载场景风险更低。 | 若构建 `v9am`，**直接合并 `lifetime.diff`** |
| 2 | `xeRecResetGraphicsEngine` 中 `own` pending-bank 重提位于 `gdrst` 判断前并覆盖 `ownAfterOrig`（含本次新发现 `asusBcsOriginalReset` 同类缺口） | [kern_gen11.cpp:17101-17109](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L17101-L17109)、[L17028-17031](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L17028-L17031) | **仍存在** | **P2（异常复位路径精度）**：当前 `xe-rec-resets=0` 未触发；若未来发生仅 `kick` 而未真实 `GDRST` 的轻复位，`L17103` 先于 `gdrst` 计算执行且覆盖 `ownAfterOrig` 破坏诊断对比。本次审计额外发现 `v9al` `P2-2` 扩展的 `asusBcsOriginalReset`（`L17028-17031`）也未检查 `eng->0xa4 & 0xc` 排除纯 `kick` 路径（虽 `shouldResubmit` 已有三重门槛，仍应一并门控）。 | 若构建 `v9am`，**合并 `gdrst` 门控 + `flags` bit 6（`ownPendingResubmitted`）+ `asusBcsOriginalReset` 排除 `kick`** |
| 3 | `startGraphicsEngine` 开机/唤醒专用 ForceWake ACK 超时后无条件写寄存器 | [kern_gen11.cpp:11888-11936](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L11888-L11936) | **仍存在** | **P2（极端唤醒防御）**：Render bit 5（`L11889`）与 Blitter bit 5（`L11932`）轮询 50 ms 后未判超时即继续写寄存器；其中 `0x9524`（`GEN11_SUBSLICE_UNIT_LEVEL_CLKGATE`，`L11908-11909`）为**非 masked RMW**，若极端唤醒 ACK 失败读出 `0xFFFFFFFF` 会原样写回。目前健康启动全部 ACK 成功（`xe-rowchk-post` 与 `xe-v9q-bcs-psmi` bit 31 均为 1）。 | 若构建 `v9am`，**增加 `xe-boot-fw-ack-timeouts` 计数；Render ACK 失败时跳过 `0x9524` 非 masked RMW** |
| 4 | 诊断完备性 3 项小修：`snapStreamer` `valid` 位、CCS switch-wait 超时计数、BCS `1033` 返回事件 | [ASUSGpuResetDiag.hpp:68-74](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/ASUSGpuResetDiag.hpp#L68-L74)、[kern_gen11.cpp:3325-3328](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L3325-L3328)、[L2765-2771](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/source/kern_gen11.cpp#L2765-L2771) | **仍未合并** | **P3（可观测性完善）**：`flag1c3c` 读失败时不应置 `valid=1`；`xePrepSubmit` 仅统计 `eng==2`（BCS）switch-wait 超时未统计 `eng==1`（CCS）；`xeRbWriteStamp` 缺返回配对事件 `33`（`1033`）。不影响功能与稳定性。 | 若构建 `v9am`，**顺手一并收口** |
| 5 | `shutdown_stall_2026-12-11-152212.shutdownStall` | `/Library/Logs/DiagnosticReports/shutdown_stall_2026-12-11-152212.shutdownStall` | **已关闭（非 GPU）** | **无 GPU 风险**：`spindump -i` 解码证实 2s+1s 关机停顿期间 `IntelAccelerator` 全程空闲（`<0.001 s` CPU），仅 `SiriSuggestionsBookkeepingService`、`UsageTrackingAgent` 与苹果 DriverKit HID/Serial 扩展活跃。 | **关闭，无需处理** |

另复核系统环境：`/System/Volumes/Data` 当前可用空间 **`15 GiB`**（使用率 83%，较 Codex 排查时的 7.6 GiB 已改善）；`local.asus.k3502za-wake-source-capture` 在 `launchctl list` 中正常登记且退出码 `0`。

---

## 四、后续决策建议

- **方案 A（推荐默认）：继续稳定使用 `v20` (`v9al`)，暂不改动 EFI。**
  - 理由：方向 1 已证伪为重负载优先级与桌面资源争用（非 Bug），方向 2 的 4 项均为低频/异常路径的防御性加固，当前 `v20` 所有运行态计数全绿（`resets=0`、`ui_timeout=0`、`rcs_el1_seen=0`、`csb_sem_fix_n=0`、`fwack-timeouts=0`）。
- **方案 B（可选洁癖收口）：构建纯防御性 `v9am` 候选版本（零调度逻辑改动）。**
  - 范围严格限定为方向 2 的 4 项防御性/生命周期/诊断补丁（`lifetime.diff` + `gdrst` 重提门控含 `asusBcsOriginalReset` + 开机 ForceWake ACK 超时防护 + 3 项诊断完备性），**完全不动 `rcs_single_el`、`high_pri_credits` 与 `async_ccs`**。
  - 编译并跑通全套 ASan/UBSan/TSan 主机单测后，再由用户决定是否部署测试。

（注：本次排查全程未改动任何已封板基线、未写入 EFI、未触发重启。）
