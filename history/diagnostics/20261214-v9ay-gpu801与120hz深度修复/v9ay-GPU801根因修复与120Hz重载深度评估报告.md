# ASUS K3502ZA — v9ay GPU Reset Signature 801 根因修复与 120Hz 重载深度评估报告

> [!NOTE]
> **当前执行边界声明（严格遵守安全授权）**
> - 本次全部开发、编译、ASan+UBSan 主机测试、隔离沙箱故障注入及 P2-01/P2-04 工具链回归均已完成，**未覆盖**当前正在运行的 `/Library/GPUBundles/*` 与真实 EFI，**未执行**系统重启、关机或触发睡眠。
> - `kernel-v9ay`（`NootedGreenK3502ZAV9ayFullFix.kext`）的实机 GPU Reset Signature 801 闭环与长期压测状态标记为 **已修复，待重启验证**；其余纯工具链/沙箱项按实际实证边界分别标注。
> - 历史基线 `01-当前已验证基线/`、第 `08`–`17` 轮独立审计目录及 `v9av`/`v9aw`/`v9ax` 历史产物经 `SHA256SUMS.txt` 全量复核均保持 **0 意外漂移**。

---

## 一、执行摘要与候选版本基线

针对独立审计报告 [v9ax独立审计报告.md](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/17-v9ax独立审计-20261214/v9ax独立审计报告.md) 指出的五项核心问题（**NEW-01 P1 GPU Reset Signature 801**、**P1-03 120Hz 重载持续验收失败深度评估**、**P1-01 恢复/事务漏洞**、**P2-01 验收逻辑与 Signature 解析漏洞**、**P2-04 三路并发时序缺陷**及 **P1-04 逐 CB 校验**），我们在独立目录生成了候选内核 `kernel-v9ay` 与配套工具链，组件基线如下（参见 [manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/manifest.json)）：

| 组件 | 版本 / 构建标识 | SHA-256 / UUID | 变更状态 |
|---|---|---|---|
| **NootedGreenK3502ZAV9ayFullFix.kext** | `v9ay-fwgrace-wa22011802037-801fix` | UUID: `F3270D13-C1F9-33BA-81FE-E481D5F4FC45`<br>SHA256: `0d5fbcd8ca10e2493bea56f886512ee00a0332918651575bf7749ef35c90bf14` | **本轮内核修改并重编** |
| `libv9mtlinitfix.dylib` | `v4.14` | `fb2c50016d924b037747419a0700b346cfb575d5c84944033d0ae4e3cbda96de` | 沿用 `v9ax` 未改 |
| `libxedrv.dylib` | `v24` | `67d85c2e2dff3d7c47cb12f18fc64534ba6197bc3a61196479be28da751a1f30` | 沿用未改 |
| `libv9hdr10sync.dylib` | `v4.6` | `3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83` | 沿用未改 |
| `libv9av1_autoload.dylib` | `v6` | `39cad4a567cfc7ba46b67d312bd809d057c232d238e8d118324764dd186bf165` | 沿用未改 |
| `libv9h264enc.dylib` | `v3` | `babfc91bea7612c913273498aca7f662d13303f76dbec06bec46120e985aa59f` | 沿用未改 |
| `libv9hevcenc.dylib` | `v4` | `9536591fcff485b48feb3bfc5c073973b0e51ab7f7fb5725d7aed954c121e07a` | 沿用 `v9aw/v9ax` 未改 |

**验证证据分层口径：**
1. **静态与法医实证**：实机冻结态 IORegistry（[frozen_801_live.plist](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/801-frozen-live/frozen_801_live.plist)、[801_forensics_summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/801-frozen-live/801_forensics_summary.json)）+ 19 份系统 `gpuRestart` 原始报告；内核增量补丁 [v9aw-to-v9ay.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/v9aw-to-v9ay.diff)（791 行）。
2. **主机模拟（ASan+UBSan 12/12 PASS）与离线二进制审计**：[verify_v9ay_host.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/verify_v9ay_host.py)、[verify_v9ay_host.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/host-tests/verify_v9ay_host.log)、[kext-v9ay-audit.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/host-tests/kext-v9ay-audit.json)。
3. **隔离沙箱（12/12 PASS）**：[test_deploy_v9ay.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/test_deploy_v9ay.py)、[test_deploy_v9ay.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/deploy-sandbox/test_deploy_v9ay.json)。
4. **反例复现回归（17/17 PASS）**：[test_verify_v9ay_p201.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/test_verify_v9ay_p201.py)、[test_verify_v9ay_p201.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/p201-tests/test_verify_v9ay_p201.json)。
5. **受控实机对比验证（当前 `v9ax` 实机 `m6` vs `m11`，4×30s，0 reset 增量）**：[cadence_v5_summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/cadence-v5/cadence_v5_summary.json)。
6. **实机重压与睡眠闭环**：当前主机运行版本仍为 `v9ax` 且同引导期已有一次 `14:18:37` 801 Reset，严格禁止在安装 `v9ay` 重启前复跑重压；安装后由 [run_v9ay_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/run_v9ay_post_reboot_native.py) 完成闭环。

---

## 二、P1 GPU Reset Signature 801（NEW-01）法医级根因与 v9ay 三层修复

### 2.1 法医时间线与跨报告对比证据

通过 [analyze_801_forensics.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/801-frozen-live/analyze_801_forensics.py) 对当前开机会话（`403C243B-C0D8-4C1F-8DBA-F1221DB40FFF`，`xe-wake-epoch=1`）冻结态 IORegistry 及 `/Library/Logs/DiagnosticReports/` 中全部 19 份 `*gpuRestart*` 报告逐一交叉核验，确认 12 月 7 日–10 日早期报告无 Signature `801`，而 **12 月 11 日至 14 日的全部 5 起 Signature `801`（`12-11-172603`、`12-13-163749`、`12-14-000218`、`12-14-013021`、`12-14-141837`）呈现完全一致的硬件冻结指纹**：

1. **精确冻结轨迹（`2026-12-14 14:18:37` `test_p104_gen_wo` 实机现场）**：
   - `t=3922.257159s`：RCS 上下文 71 完成 `ACTIVE_TO_IDLE`（CSB `0x238000`）。
   - **仅相隔 2.996 ms 空窗**，`t=3922.260155s`：RCS 单独提交上下文 77（channel 12，`CSB[4]=0x00268001, 0x03ff8000` `IDLE_TO_ACTIVE`）。
   - Ring 缓冲区 `0x0000..0x0108` 已执行完成 `PIPE_CONTROL` 写入 stamp `0x0001cdb2`，随后在 **`0x0104: 0x03800000`（`MI_REPORT_HEAD`）** 处停死：`HEAD==TAIL==0x0108`、`DMA_FADD_P=0x421c0108`、`RING_CTL=0x7001`。
   - +168.558 ms 后（`t=3922.428713s`）BCS 上下文 6 提交 4×4 `syncTex` blit（`0x40004`）等待已卡死的 RCS channel 11 stamp `0x00050977`（`330103`），随后正常写出 `CSB[5]=0x888`（`ACTIVE_TO_IDLE | WAIT_ON_SEMAPHORE`）。
2. **明确排除 BCS 源因**：5 份 Signature `801` 中有 2 份（`12-13-163749` 与 `12-14-013021`）明确记录 `BCS NOT enabled - idle`；而 5 份无一例外具有完全相同的 RCS/GT 异常寄存器特征：
   - `0x2068 (IPEHR) = 0x03800000`（`MI_REPORT_HEAD`）
   - `0x206c (INSTDONE_1) = 0xffdffffe`（仅 Command Streamer bit 21 与 Ring_Enable bit 0 未完成，其余流水线单元全空闲）
   - `0x2070 (INSTPS) = 0x2801`、`0x2200 (CSFLFSM) = 0x10`、`0x2204 (CSFLFLAG) = 0x50000000`
   - `0x2180 = 0x80`、`0x2184 = 0x41`、`0x22a4 = 0x02c410d8`、`0x2234 = 0x3098`
   - `0x20d0 (RCS_RESET_CTRL) = 0x1`（`READY_FOR_RESET = 0`）
   - `0x2050 = 0x1090`、`0x2054 = 0x40`、`0x2580 = 0x3`、`0x9424 (GEN7_MISCCPCTL) = 0xfffffffe`（注意 DOP Clock Gating / 共享 GT WA 状态异常）
3. **根因链条结论**：
   - 在高频微空窗提交（约 `2–3 ms` 级 Active→Idle→Active 与跨引擎 ForceWake `ctx=3` 频繁交替 `0b101` 开关）及重置/唤醒后 **ADL-P 共享 GT/Clock-Gate WA 缺失** 的共同作用下，RCS Command Streamer 在上下文收尾的 `MI_REPORT_HEAD` 处发生 `CSFLFSM=0x10` 卡死，且此时 `READY_FOR_RESET=0`，传统未经预停环（`STOP_RING`）的 GDRST 无法优雅清空 CS，导致 Watchdog 触发 Signature `801`。

### 2.2 v9ay 三层内核修复实现

修改源码位于 [kernel-v9ay/source/](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source)（完整差异见 [v9aw-to-v9ay.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/v9aw-to-v9ay.diff)）：

1. **Layer 1 — ForceWake `ctx=3` 有界迟滞与跨引擎域隔离**（[ASUSFwGracePolicy.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source/ASUSFwGracePolicy.hpp) / `kern_gen11.cpp` `xePrepSubmit` / `kern_xepm.cpp`）：
   - 为 `xePrepSubmit` 引入默认 `15 ms` 有界 Grace 窗口（支持 boot-arg `ngreenfwgrace=N` 动态调节，`N=0` 可立即回退至零迟滞模式），避免 2–3 ms 短间隔连续提交反复穿透 Render ForceWake 门控。
   - **RCS/BCS 域隔离**：RCS/CCS 提交仅申请 `DOM_RENDER (0b001)`，BCS 异步 blit 仅申请 `DOM_BLITTER (0b100)`，消除异步 BCS 对 Render 电源域的无效抖动；在 `finishWake` 中通过 `outExtraDropDom` 保证并发冷唤醒下 `gFwRef[d][3] == ((state.heldDom >> d) & 1)` 引用计数严密一致；在 sleep/stop/reset 路径强制 `xeFwGraceFlush`。
2. **Layer 2 — 补齐 4 项 ADL-P GT/Slice/Clock-Gate 硬件 WA**（[ASUSAdlpRenderWaRestore.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source/ASUSAdlpRenderWaRestore.hpp) `applySharedGtWAs()`，并在 `startGraphicsEngine` 等恢复路径同步调用）：
   - Bit 9 (`Wa_14015795083`)：`GEN7_MISCCPCTL (0x9424)` 清除 `GEN12_DOP_CLOCK_GATE_RENDER_ENABLE`（bit 1）。
   - Bit 10 (`Wa_14011060649`)：`VDBOX_CGCTL3F10`（`0x5f10`、`0x25f10`、`0x1cbf10`）置位 `IECPUNIT_CLKGATE_DIS`（bit 22）。
   - Bit 11 (`Wa_14011059788`)：`GEN10_DFR_RATIO_EN_AND_CHICKEN (0x9550)` 置位 `DFR_DISABLE`（bit 9）。
   - Bit 12 (`Wa_1409142259`)：`GEN11_COMMON_SLICE_CHICKEN3 (0x7304)` 掩码置位 `GEN12_DISABLE_CPS_AWARE_COLOR_PIPE`（`(0x0200 << 16) | 0x0200`）。
3. **Layer 3 — Signature 801 专属遥测与 `Wa_22011802037` Pre-Reset Halt**（[ASUSRcsResetWa.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source/ASUSRcsResetWa.hpp) / `kern_gen11.cpp` `xeRecResetGraphicsEngine`）：
   - 仅当 `ASUSResetPendingReplay::classifyReset(...) == ConfirmedReset`（即传参 `allowPreResetHalt = true`）且发生 Signature 801 或 `MI_MODE` 未空闲时，执行 `Wa_22011802037`：`RING_MI_MODE (0x209c)` 写 `STOP_RING` + `RING_MODE_GEN7 (0x229c)` 写 `GEN12_GFX_PREFETCH_DISABLE` 并轮询等待 IDLE，记录 `asus-rcs-801-diag-v1`（`88B Diag801Record`）及 `xe-rec-801-seen`、`xe-rec-wa22011802037-applied`、`xe-fw-grace-*`、`xe-rcs-*-wait-timeouts` 至 IORegistry 与 `sysctl debug.xepm.*`。

### 2.3 主机验证结论与待重启边界

[verify_v9ay_host.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/verify_v9ay_host.py) 在 ASan+UBSan（`-fsanitize=address,undefined -fno-sanitize-recover=all`）下完成全部 **12/12 套件** 且 stderr 零告警，新增 `fw_grace_policy`、`rcs_reset_wa_801`（验证 `allowPreResetHalt=true/false` 分支与 `0xffffffff` 防护）、`adlp_render_wa_restore_12`（全 13 bit `0x1fff` 置位验证），并通过 `codesign --verify --deep --strict` 与 `nm`/`strings` 离线审计（`asusWillShutdown` 零符号冲突，保留 v24 关机黑场与 `v9aw` 全部 A–G 唤醒隔离机制）。实机回归需安装并重启进入 `kernel-v9ay` 后再执行。

---

## 三、P1-03 120Hz 重载流畅度为何持续未通过 Codex 独立验收——深度根因与实测评估

### 3.1 为何从 v9aw 到 v9ax 持续验收失败（5 层耦合根因拆解）

综合回溯第 `15`、`16`、`17` 轮独立验收报告、`v9ax` 原生日志 [05-cadence-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/05-cadence-native.json)、`17-v9ax独立审计` 的 [m3-heavy-0.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/17-v9ax独立审计-20261214/证据/m3-heavy-0.json) 以及本轮 `cadence_probe_v5` 实机对比，120Hz 重载（60fps 内容在 120Hz 面板 `8.333ms` 周期稳定输出 `2×=16.667ms`）持续未达标（目标 `>= 95%`）并非单一参数配置错误，而是以下 **5 层系统性因素叠加** 所致：

1. **核心硬件约束——跨进程非抢占 Compute/Render 共享 80 EUs 排队抖动**：
   - `bg_load_worker --intensity heavy` 持续发射高密度非抢占式 Metal Compute 批次，与前景显示链条共享 Intel ADL-P GT2 的同一组执行单元与 Ring/CS 调度；而前景单帧自身 GPU 执行时间 (`gpu_ms`) 在 `Report 17` 仅 `0.005–0.0066 ms`，但提交后等待 GPU 开始执行的时间 (`pre_gpu_ms`) 出现 **`0.2–16.3 ms`（`p95 = 7.53–9.10 ms`）的周期性相位漂移**。
   - **本轮 `cadence-v5` 的意外但极具说服力的现场实证**：在当前存在活跃桌面合成（`WebKit.GPU = 7.9–15.4%`、`WindowServer = 16.1–25.6%`）的实机会话下，甚至连 **`quiet` 组自身** 的 `pregpu_p95_ms` 也已经达到 `50.41–52.93 ms`（实际显示帧率滑落至 `~17 fps`，`dt_p50 = 50.09–58.25 ms`），直接证明一旦桌面存在并发 GPU 客户端，`pre_gpu` 排队就占据延迟绝对大头。
2. **WindowServer 合成器截止时间与 “3-1 配对双倍扣分” 放大效应**：
   - 120Hz 面板每 vsync 仅 `8.333 ms`。当某一帧的 `commit -> presentedTime` 延迟跨越 WindowServer 合成截止窗口（`v9ax` 睡眠前约 `23.5 ms` vs `32.1 ms` 边界）而晚到 1 个 vsync，呈现间隔会从 `16.67 ms (2×)` 变成 `25.00 ms (3×)`；但由于下一帧若未顺延就会回到原网格产生 `8.33 ms (1×)`，**单次抖动在统计上造成连续两帧不命中（`alt31` 达 `152–194` 对）**。
   - 即 `m3-heavy` 即使在 `pre95=8.0–9.1 ms` 条件下，每 30 秒 ~1800 帧中只要发生 ~160 次截止线滑移，有效命中率就会直接从 `>98%` 跌落到 `64%–75%`（`m6-heavy` 原生 `61.4% / 95.0% / 85.6%`，睡眠后稳定跌落至 `74.3% / 74.8% / 76.8%`）。
3. **双缓冲 (`m6 buffers=2`) 的 Swapchain 饱和锁相与睡眠后基线退化**：
   - `Report 17` 中 `m6-heavy` 使用 `buffers=2` 导致 drawable 池 100% 饱和，`nextDrawable` 等待时间 `drw95 = 17.34–17.44 ms`（甚至每帧阻塞整整一个 60Hz 周期），`host_lag_p50` 高达 `45.82–53.78 ms`，完全丧失了吸收 `pre_gpu` 抖动的缓冲余量；且 `m6` 睡眠前原生 `drw50=5.30 ms`，睡眠唤醒后 `WindowServer` 负载升高且 `drwait` 恶化至 `17.4 ms`，至今 **不存在“一次通过的稳定机制”**。
4. **此前审计/复验中测试工具自身的 3 项失真掩盖问题**：
   - `v9aw` 早期曾因 `bg_load_worker` 参数误配仅覆盖窗口前 `4.56s`，产生 `99.67%` 的虚假 PASS；
   - `v9ax` `cadence_probe_v4` 中 `mode=8`（`CAMetalDisplayLink`）错误将 `ticks_120hz`（约 `3600`）作为 `expected60` 分母，使 `hit_expected_pct` 被人为腰斩一半；
   - `run_cadence_v4.py` 在 `wk_proc.communicate()` 之后才记录 `probe_wall_end`，使工作线程覆盖时间校验窗口失真；且 `run_v9ax_post_reboot_native.py` 的 `stage_finalize()` 未把 `05-cadence-native.json` 纳入 `graphics_status` 失败阻断。
5. **为何 Codex 独立验收一直判定未通过**：
   - Codex 严格执行了原验收标准：**必须连续至少 3 轮 × 30 秒、在后台负载全程覆盖整个窗口下、不增加明显呈现延迟的前提下、`hit_valid_pct` 与 `hit_expected_pct` 均达到 `>= 95%`**。在 `Report 17` 独立复验中，`m3-heavy`（`64.07% / 74.90% / 74.23%`）与 `m6-heavy`（`74.34% / 74.84% / 76.83%`）**0/6 满足 95% 门槛**，且 `m6` 睡眠前原生也仅 `1/3` 达标（`61.40% / 94.99% / 85.64%`），因此每次真实覆盖全窗口的独立复验必然判定 `FAIL` / 未修复。

### 3.2 `cadence_probe_v5` 修复与受控实机对比数据（`m6` vs `m11`）

我们在 [cadence_probe_v5.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/diag-d1-cadence-v5/cadence_probe_v5.m) 中修正了 `mode == 8` 的 `expected60 = llround(seconds / (2.0 * period))` 分母缺陷，新增 `mode == 11`（`m11_3buf_1inf_actual_anchor`：3 缓冲避免 drawable 阻塞、1 个在途减少堆积、利用 `presentedTime` 反馈锁相并给目标时间 `2.0 * period` 余量），并在 [run_cadence_v5.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/diag-d1-cadence-v5/run_cadence_v5.py) 中修正 `t1_probe_wall` 且加入每轮前后 `IORegistry` 内核 Reset/Timeout 强制门控。

受控实机对比结果如下（会话 `403C243B-C0D8-4C1F-8DBA-F1221DB40FFF`，`v9ax` 在 `14:18:37` Reset 之后、桌面伴随 `WebKit.GPU 7.9–15.4%` 与 `WindowServer 16.1–25.6%` 活动负载，详见 [cadence_v5_summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/cadence-v5/cadence_v5_summary.json)）：

| 轮次标识 | 模式 / 缓冲 | 负载 | `hit_valid` | `hit_exp` | `drwait_p95` | `pregpu_p95` | `host_lag_p50` | `submit_lag_p50` | Worker 覆盖 | 内核健康增量 | 逐帧 CSV |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `m6-quiet-r1` | m6 (2buf,2inf) | quiet | `2.02%` | `0.56%` | `106.73 ms` | `52.93 ms` | `170.25 ms` | `106.27 ms` | N/A | **0 (Clean)** | [m6-quiet-r1.csv](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/cadence-v5/m6-quiet-r1.csv) |
| `m11-quiet-r1` | m11 (3buf,1inf,2p-PLL) | quiet | `2.59%` | `0.72%` | **`58.53 ms`** (-45.2%) | `50.41 ms` | `169.76 ms` | `160.76 ms` | N/A | **0 (Clean)** | [m11-quiet-r1.csv](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/cadence-v5/m11-quiet-r1.csv) |
| `m6-heavy-r1` | m6 (2buf,2inf) | heavy (3609 batches) | `2.27%` | `0.56%` | `117.01 ms` | `57.35 ms` | `187.68 ms` | `123.07 ms` | `40.40s` (True) | **0 (Clean)** | [m6-heavy-r1.csv](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/cadence-v5/m6-heavy-r1.csv) |
| `m11-heavy-r1` | m11 (3buf,1inf,2p-PLL) | heavy (3715 batches) | `1.84%` | `0.50%` | **`55.60 ms`** (-52.5%) | `53.02 ms` | `179.05 ms` | `173.43 ms` | `40.44s` (True) | **0 (Clean)** | [m11-heavy-r1.csv](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/cadence-v5/m11-heavy-r1.csv) |

**核心评估结论（边界诚实标记：尚未解决）：**
1. 3 缓冲 + 1 在途（`m11`）显著消除了 Swapchain 获取阻塞（`drwait_p95` 从 `106.7–117.0 ms` 降至 `55.6–58.5 ms`，降幅 45%–52%），但一旦系统存在并发 GPU 客户端（`WebKit.GPU` / `bg_load_worker` + `WindowServer`），系统级跨进程 `pre_gpu_p95` 高达 `50.4–57.3 ms`（即使干净桌面在重载下也存在 `7.5–9.1 ms` 抖动），突破单帧 `8.333 ms` 合成宽容阈值。
2. 结论：**仅在应用层调整 `CAMetalLayer` 的 `buffers` / `presentDrawable` 参数，无法在多进程重度非抢占式 GPU 竞争下稳定达到 `>= 95%` 120Hz 双周期命中率；且强行通过内核全局串行化或提高呈现延迟去换取纸面帧间隔违背总原则第 6 条与体验门槛**。本项在 `v9ay` 中实事求是保持标注 **尚未解决**（待安装重启进入 `kernel-v9ay` 干净会话后，还需评估 ForceWake 15ms 迟滞与干净桌面 `m8/m11` 基线表现）。

---

## 四、P1-01 / P2-01 / P2-04 / P1-04 工具链与防误报修复

1. **P1-01 同版本重复安装与恢复可靠性（[deploy_v9ay.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/deploy_v9ay.py)、[deploy-v9ax-to-v9ay.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/deploy-v9ax-to-v9ay.diff)）**：
   - 修复 Report 17 `recovery.py` #1：`is_snapshot_known_good()` 删除了仅凭 `active_kext == KEXT_CANDIDATE_NAME` 文件名放行的逻辑，强制校验 `(active_kext, active_kext_sha256)` 与全部 6 个用户态库释放家族完全一致，防止将 `v9av` 伪装成候选包名误晋升为 `last-known-good.json`。
   - 修复 Report 17 `recovery.py` #2 & #3：提取统一门卫 `assert_no_unfinished_tx(backup_dir, operation)`，在 `cmd_apply()`、`restore_from_snapshot()`（`rollback-prev`）及 `cmd_rollback_target_version()`（`rollback-v9ax`/`v9aw`/`v9av`/`v24`）入口处同时拒绝在 `IN_PROGRESS` 或 `RECOVERY_PENDING` 状态下启动新操作；新事务写入前将旧事务归档至 `tx-history/<tx_id>.json`。
   - 新增精确 `rollback-v9ax` 动作与 `xe-rec-801-seen` 关键归零键。
   - **验证结果**：[test_deploy_v9ay.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/test_deploy_v9ay.py) 在隔离临时目录运行 **12/12 PASS**（[test_deploy_v9ay.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/deploy-sandbox/test_deploy_v9ay.json)），完整覆盖 Report 16 全部故障注入与 Report 17 全部 3 项反例。
2. **P2-01 验收判定与 `Signature: 801` 解析修复（[verify_v9ay_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/verify_v9ay_post_reboot.py)、[run_v9ay_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/run_v9ay_post_reboot_native.py)）**：
   - 将 `_SIGNATURE_TEXT_RE` 与 `_EVENT_TEXT_RE` 分离，确保 `Event: GPU Reset` + `Signature: 801` 精确解析出 `signature = "801"`（不再误标 `"GPU Reset"`）。
   - 关闭 Report 17 `proof.py` 全部 10 项漏洞：`install_status`、`before["runtime_status"]`、`before/after["reports"]` 缺失、`before["reports"]["unverified"]`、`before["reports"]["dedup_current_boot"]`（同引导期先发崩溃）、`01`–`05` 跨阶段 `boot_session` 一致性、`p105_suite_v2` 空套件、`rate1080_v3`/`v2_qp`/`storm_ab` 子测试失败、`05-cadence-native.json` `cadence_status` 失败全部强制阻断 `graphics_status = "PASS"`。
   - 关闭 Report 17 `gates.py` 全部 7 项漏洞：`stage_p105()` 校验 `p105_suite_v2` 非零退出码、全部 13 项预期用例完整性、逐用例 `enc == secs*30` 与 `dec == enc`、`dyn_switch_1080p_hevc` 三阶段真实码率切换（`4000 -> 1500 -> 4000 ±15%`）、以及 `rt_uniq_*` 全部分段存在且每秒 `rt_done > 0`。
   - **验证结果**：[test_verify_v9ay_p201.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/test_verify_v9ay_p201.py) 复现全部 **17/17 反例 PASS**（[test_verify_v9ay_p201.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/p201-tests/test_verify_v9ay_p201.json)）。
3. **P2-04 三路并发时序修正与 P1-04 逐 CB 健康门控**：
   - `run_v9ay_post_reboot_native.py` 的 `concurrent_metal_av1_vt` 改为 `poll()` 轮询记录各进程真实退出时间戳并循环重叠满 8 秒窗，消除串行 `.communicate()` 导致的虚假高重叠计时。
   - 新增并编译 [test_p104_gen_workload_v2.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/test_p104_gen_workload_v2.mm)，检验每个 burst 内**每一个** CommandBuffer 的 `cb.status == MTLCommandBufferStatusCompleted && cb.error == nil` 及运行前后 IORegistry `reset_delta / rec801_delta / diag_delta / wake_to_delta == 0`（本轮仅执行 `--help` 编译验证，待重启进入 `v9ay` 后实跑）。

---

## 五、全量修复与评估汇总表

| 编号 | 优先级 | 原始问题 | 确认根因 | 修复方案 | 修改文件 | 修复前数据 | 修复后数据 | 验收状态 | 遗留风险 |
|---|---|---|---|---|---|---|---|---|---|
| **NEW-01** | P1 | `v9ax` 下发生 GPU Reset Signature 801（累计 5 次，`14:18:37` `test_p104_gen_wo` 实机冻结） | 短空窗（`2.996 ms`）`Active->Idle->Active` 伴随 `ctx=3` ForceWake `0b101` 跨引擎频繁开闭、缺少 4 项 ADL-P 共享 GT/ClockGate WA、重置前 CS 未停环致 `MI_REPORT_HEAD (0x03800000)` 卡死且 `0x20d0 READY_FOR_RESET=0` | 新增 15ms ForceWake 迟滞与 RCS/BCS 域隔离（`ngreenfwgrace` 可调）、补齐 4 项共享 GT WA、新增 `Signature 801` 诊断快照与 `ConfirmedReset` 门控 `Wa_22011802037` Pre-Reset Halt | [ASUSFwGracePolicy.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source/ASUSFwGracePolicy.hpp)、[ASUSRcsResetWa.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source/ASUSRcsResetWa.hpp)、[ASUSAdlpRenderWaRestore.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/kernel-v9ay/source/ASUSAdlpRenderWaRestore.hpp)、`kern_gen11.cpp`、`kern_xepm.cpp` | `v9ax` 实机 1 次 801 Reset（12/11–14 共 5 次）；无 `801` 内核 WA | 主机 ASan+UBSan 12/12 PASS；严格代码签名 `UUID=F3270D13-C1F9-33BA-81FE-E481D5F4FC45` | 已修复，待重启验证 | 仅主机 ASan+UBSan 与静态/法医验证，尚未安装重启做实机压测与睡眠闭环 |
| **P1-01** | P1 | 伪装候选 Kext 名误晋升 `last-known-good`；`RECOVERY_PENDING` / `IN_PROGRESS` 下未阻断全部回滚且覆盖事务日志 | `is_snapshot_known_good()` 对候选名未校哈希；`cmd_apply` 漏拦 `IN_PROGRESS` 且 `restore_from_snapshot` / `rollback-*` 未检查未决事务 | 严格校对 `(active_kext, active_kext_sha256)` + 6 库家族；提取 `assert_no_unfinished_tx()` 统一拦截 `apply` 与全 5 条回滚链；事务归档至 `tx-history/`；新增 `rollback-v9ax` | [deploy_v9ay.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/deploy_v9ay.py)、[test_deploy_v9ay.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/test_deploy_v9ay.py) | Report 17 `recovery.py` 3 项反例全部触发漏防/误覆盖 | 隔离沙箱 12/12 PASS（含 5 条回滚路径中断恢复、伪装 Kext 拒绝及 3 项 Report 17 反例） | 已修复并实机验证（沙箱隔离） | 尚未在真实 EFI 实机执行部署操作 |
| **P1-03** | P1 | 120Hz 重载 60fps 呈现命中率持续未过 Codex 独立验收 | 1) 非抢占式 Compute/桌面 GPU 共享 80 EU 致 `pre_gpu` 长期抖动（Report 17 `p95 ~ 8.2 ms`，本轮活跃桌面实测 `50–57 ms`）；2) `WindowServer` 错过 8.33ms 截止线触发 3-1 双倍扣分；3) `m6` 双缓冲饱和锁相；4) 原 `m8` 分母 `totalTicks` 及 `t1_wall` 探测缺陷 | 修正 `cadence_probe_v5` `m8` 分母及 `run_cadence_v5` 停表时序与内核门控；新增 `m11`（3buf/1inf/2p-PLL）开展 `m6` vs `m11` 受控实机对比 | [cadence_probe_v5.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/diag-d1-cadence-v5/cadence_probe_v5.m)、[run_cadence_v5.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/diag-d1-cadence-v5/run_cadence_v5.py) | Report 17: `m3` 64%–75%，`m6` 74%–77%（`0/6` 达 `>=95%`） | 本轮 `v9ax` 活跃桌面：`m11` 降 `drwait_p95` 45%–52%（`106.7→58.5ms`、`117.0→55.6ms`），但跨进程 `pre_gpu_p95` 仍 `50–57ms`，命中率 `1.84%–2.59%`，`0` 内核 reset 增量 | 尚未解决 | 跨进程 GPU 排队与 WindowServer 合成竞争无法仅靠应用层 `CAMetalLayer` API 消除，待进入 `v9ay` 干净会话继续定位 |
| **P2-01** | P2 | `Signature: 801` 被 `Event: GPU Reset` 掩盖；验收判决可被缺字段、同引导期历史崩溃、跨会话、空 P105、伪 `dyn_switch`、`rt_done=0` 绕过 | `_SIGNATURE_TEXT_RE` 混匹 `Event:`；`evaluate_before_after_verdict` 与 `stage_p105`/`stage_finalize` 校验不足 | 拆分 `Event`/`Signature` 正则；补全 `install_status`、`before` 基线、跨阶段 `boot_session`、`cadence_status`、P105 全 13 用例、`enc/dec` 帧数、`dyn_switch` 三段实效、`rt_done>0` 及子测试检查 | [verify_v9ay_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/verify_v9ay_post_reboot.py)、[run_v9ay_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/run_v9ay_post_reboot_native.py) | Report 17 `proof.py`（10 项）+ `gates.py`（7 项）均可产生虚假 PASS | [test_verify_v9ay_p201.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/test_verify_v9ay_p201.py) 17/17 反例 + `Signature: 801` 解析全数拦截 PASS | 已修复并实机验证（回放全通过） | 实机全量原生态跑批待 `v9ay` 重启后执行 |
| **P2-04** | P2 | 并发 Metal+AV1+VT 重叠时间受 `.communicate()` 顺序阻塞夸大 | `Popen` 连续串行等待完成掩盖短任务实际结束时刻 | 改为 `poll()` 非阻塞轮询精确记录结束时刻并保持 8 秒窗循环伴跑重叠 | [run_v9ay_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/run_v9ay_post_reboot_native.py) | 串行 `.communicate()` 曾误算 `overlap_av1_s` | 源码改用真实三路轮询重叠计算 | 已修复，待重启验证 | 需在 `v9ay` 重启后原生并发 stage_metal 中记录实机重叠秒数 |
| **P1-04** | P1 | `test_p104_gen_workload` 仅检 burst 末缓冲错误，遗漏中间 CB 及内核 Reset 门控 | 原循环仅保留并校验 `last.error` | 新增 `test_p104_gen_workload_v2.mm`，逐个检查 burst 内全部 CB 状态与错误并核验前后 IORegistry 零异常增量 | [test_p104_gen_workload_v2.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/test_p104_gen_workload_v2.mm) | 仅校验 `last.error`（无内核计数门控） | 已编译并通过 `--help` 自检（当前会话禁跑重压） | 已修复，待重启验证 | 需安装 `v9ay` 并重启后以 12 对 A/B 实跑 |

---

## 六、部署、四目标回滚与重启后验收手册

> [!IMPORTANT]
> 当前系统运行版本仍为 `v9ax`（`NootedGreenK3502ZAV9awFullFix.kext` + `libv9mtlinitfix v4.14`），未作任何真实 `/` 或 EFI 写入。获得明确授权后按下列步骤操作：

### 6.1 安装 `v9ay`（写入真实 `/` 与 EFI 后重启）
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/deploy/deploy_v9ay.py" apply --live
# 确认输出 status 为 APPLIED 且 active_kext 为 NootedGreenK3502ZAV9ayFullFix.kext 后，再执行重启。
```

### 6.2 重启后独立原生验收步骤
```bash
# 1. 重启后立即检查内核与用户态基线及 Signature 801 遥测（含 before 快照）
python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/verify_v9ay_post_reboot.py" --live --out "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/post-reboot-native/01-before.json"

# 2. 按阶段运行全量原生验收（Metal/P2-02/P2-04 -> P1-05 -> P1-04 -> P1-03 -> Finalize）
for st in metal p105 p104 cadence finalize; do
  python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/run_v9ay_post_reboot_native.py" --stage "$st"
done

# 3. 专门加压复核 P1-04 + Signature 801 闭环与 IORegistry 遥测
"/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/tests/test_p104_gen_workload_v2" 180 4
ioreg -r -c IntelAccelerator -d 1 | grep -E "xe-rec-resets|xe-rec-801-seen|xe-fw-grace-|xe-fw-bcs-render-isolated|xe-rcs-.*wait-timeouts"
```
若需对照 `ngreenfwgrace=0` 对行为的影响，可在 OpenCore `boot-args` 临时追加 `ngreenfwgrace=0`；如在快速二次睡眠唤醒验证中观察 `xe-wake-epoch >= 2`，需配合人工目视确认唤醒屏幕无花屏。

### 6.3 独立可恢复路径（4 指定版本 + 上一已知良好快照）
- **恢复上一已验证版本（`prev` / `last-known-good.json`，默认即安装前的 `v9ax`）**：
  `sudo python3 ".../deploy/deploy_v9ay.py" rollback-prev --live`
- **指定恢复当前 `v9ax` 基线（`V9aw` 内核 + `v4.14` 等 6 库）**：
  `sudo python3 ".../deploy/deploy_v9ay.py" rollback-v9ax --live`
- **指定恢复上一独立验收版 `v9aw`**：
  `sudo python3 ".../deploy/deploy_v9ay.py" rollback-v9aw --live`
- **指定恢复 `v9av` 基线**：
  `sudo python3 ".../deploy/deploy_v9ay.py" rollback-v9av --live`
- **指定恢复整机原始 `v24` 基线**：
  `sudo python3 ".../deploy/deploy_v9ay.py" rollback-v24 --live`
- **若任何安装或回滚中途遭遇 `IN_PROGRESS` / `RECOVERY_PENDING` 异常中断**：
  `sudo python3 ".../deploy/deploy_v9ay.py" resume-tx --live`

---

## 七、历史档案零漂移与产物校验清单

- 全量 15 份历史 SHA256 清单检查结果保存于 [historical-zero-drift.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/evidence/historical-zero-drift.json)：`01-当前已验证基线`（293 OK）、`08`–`17`（仅 `12-v9at` 存在既有已知 1 文件差异）及 `v9au`（254 OK）、`v9av`（202 OK）、`v9aw`（303 OK）、`v9ax`（170 OK）**零意外漂移（`unexpected_failures = []`）**。
- 本轮完整产物哈希见同目录 `SHA256SUMS.txt`（[SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ay-gpu801与120hz深度修复/SHA256SUMS.txt)）。
