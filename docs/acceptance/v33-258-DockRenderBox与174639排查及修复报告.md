# Dock RenderBox 同步修复、17:46:39 `.gpuRestart` 分析与 `v4.48` 混合写入修复报告

日期：2026-12-23  
独立工作区：[258-DockRenderBox与174639排查及修复-20261223](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223)  
基线来源：`255-v31KpiFix三次审计全面修复与部署-20261222`（当前系统在线加载哈希与 `255` 一致）；未修改 `01-当前已验证基线/`、`255/`、`256/`、`EFI` 或 `/Library/GPUBundles/`。

> [!NOTE]
> 检查发现仓库中另有未部署的 `256-v32全面复审修复与部署-20261223/`（`13:12–13:24` 生成的 `v33` 草稿，`autoload` 不含 Dock 放行，但其 `mtlinitfix` 已在 `V32-P0-3` 中修复了 `managed_signal_crit`）。本次严格基于在线 `255` 基线做最小、可独立验证与回滚的修改，未混入未启动验证的 `v33` 改动（例如 constructor 后台线程化可能竞争 Dock 首帧 RenderBox）。若后续评估 `256`，请保留本次 `Dock` 放行与独立 kill-switch。

---

## 一、Step 1：`libv9av1_autoload.dylib` (`v6.5`) — 仅放行 Dock 的 `hdr10sync`

- 源码：[v9av1_autoload_v6_5.c](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/autoload/v9av1_autoload_v6_5.c)
- 改动：
  1. 仿照 `v30` 的 `is_hdr10_sync_allowed_loginwindow()`，新增 `is_hdr10_sync_allowed_dock()`，仅对精确匹配 `"Dock"` 的进程放行 `load_hdr10_sync()`；
  2. 增加独立 kill-switch：`V9HDR10_DOCK_DISABLE`、`/tmp/v9hdr10-dock-disable`、`/Library/GPUBundles/v9hdr10-dock-disable`；
  3. `"Dock"` 继续被 `load_mtl_initfix()`、`register_av1_vt()`、`register_h264_enc_vt()`、`register_hevc_enc_vt()` 拒绝；`"com.apple.dock.extra"`、`ControlCenter`、`NotificationCenter`、`SystemUIServer`、`Spotlight` 等继续全部拒绝；
  4. 已核实 `libv9hdr10sync.dylib` (`v4.13`) 的 `g_is_system_compositor` 仅匹配 `"WindowServer"`（或 `V9HDR10_TEST_COMPOSITOR`），因此 `"Dock"` 将以 `full-client` 模式加载（包含 `renderbox_sync`）。
- 产物与校验：
  - [libv9av1_autoload.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/stage/libv9av1_autoload.dylib)：`36336` bytes，SHA-256 `028af27aa611b295afb4531f4affd78ee5dc0675493a06bf027b78e12f3eb24c`
  - 签名：`com.k3502za.v9av1.libv9av1_autoload`，`codesign --verify --strict` 通过；导出符号与 `255` 完全一致（`_v9av1_autoload_version` 返回 `6`，`_v9av1_ensure_registered`）。
- 单元测试：[test_autoload_v6_5_unit.c](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/tests/test_autoload_v6_5_unit.c) 在 `-O2` 和 `ASan+UBSan` 下全部通过（`AUTOLOAD_V6_5_UNIT_TESTS_PASS (version=6)`），覆盖 `Dock`、`loginwindow` 独立开关、`com.apple.dock.extra`/系统进程拒绝、`WindowServer` 拒绝及 `join_path` 边界检查。

---

## 二、Step 2：`17:46:39` `WindowServer` sig `803` `.gpuRestart` 与后续 `18:22:38` Watchdog 关联分析

### 2.1 `17:46:39` 现场事实
- 转储：[Kernel_2026-12-23-174639_123456deMacBook-Pro.gpuRestart](file:///Library/Logs/DiagnosticReports/Kernel_2026-12-23-174639_123456deMacBook-Pro.gpuRestart)（无 `.tailspin`：`DumpGPURestart[4684]` 于 `17:46:40.665` 触发 `tailspin save exited abnormally 1` 及 `com.apple.CrashReporterSupportHelper` 沙盒拒绝）。
- **与 `17:26–17:29` Dock 附近闪屏无关**：`17:39` 之前 `xe-rec-resets=0`、`xe-wake-timeout-count=0`、`recoveryCount=0`。本次挂起始于 `17:46:27.323`（触控板活跃操作期间），`17:46:28.323` 首次记录 `waitForStamp` 1s 超时（`stamp 229700`, `gpu_stamp=229697`）。
- 寄存器与历史对比（`174639` vs `133237` vs `124137` vs `015611`）：
  - `[0x9424]=0xfffffffe`、`[0x9420]=0x0`、`[0x2050]=0x1090`、`[0x22050]=0x1090` 在所有近期转储中完全一致，属本机常态值，非本次异常特征；`xe-wake-5001-count=1` 也只是开机 `internalFb` 唤醒计数。
  - `WindowServer`（`hw context ID[7]`，`Index 1`: `0x2ec50/0x2ec4e`）在执行 batch buffer `0x47241000`（停在 `BB_ADDR=0x472429e4`）后的 `RCS 0x4184: PIPE_CONTROL (0x7a000004, dw1=0x00104598, addr=0x40001040, imm=0x2ec4f)` 处停滞；`INSTDONE=0xff9fffff`（`CS, SDE`），`INSTDONE_CS=0xf9ffff90`，且 `DSS2`/`DSS3` `INSTDONE_ROW=0x8610f067` 显示 EU 线程尚未结束。
  - 同时 `BCS` 为 disabled（`RING_CTRL=0x7000`）但 `RING_HEAD=0x5d0038b0 != RING_TAIL=0x38b8`，`IPEHR=0x0e009002`（`MI_SEMAPHORE_WAIT`，`opcode=0x1c`, wait mode=1, compare GTE, len=4 dwords），`[0x2220c]=0x0e009002`；其环内容 `0x415b6000` 同样跳转到 `0x47241000` 并向 `0x40001040` 写入 `0x2ec40`（`Index 1` 更早的 stamp）。
  - **关键共同特征**：`2026-12-21-124137`（sig `813`）、`2026-12-23-133237`（sig `813`）与 `2026-12-23-174639`（sig `803`）三次 `WindowServer ctx 7` 挂起均同时呈现：`RCS` 卡在 `PIPE_CONTROL 0x7a000004` + `BCS IPEHR=0x0e009002` + **`stampIdx=32` 忙且无关联 channel**（`17:46:35.366` 记录 `GPURestartSkipped stampIdx=32 type=4: no channel associated with stamp_idx 32`）。
  - 本次 `17:46:36.367` 因 `checkGPUProgress()` 同时信号了 **`channel 1`（WindowServer）**，得以执行 reset 并恢复（`xe-rec-rcs-reset-ok=1`、`xe-rec-rcs-post-cb-ok=1`、`xe-rec-l3mocs-restores=2`、`xe-rec-wa-reapplies=3`、`17:46:45.188 Clean slate`）。
  - 其他时间相关性（仅作记录，无因果证明）：`17:46:24.605` `WebKit.GPU[3403]` 记录过 `IPC::Signal::signal Could not send mach message, error 10000003`；`17:46:39` 前 `xe-wake-bcs-timeout-count=2`、`xe-wake-nonbcs-timeout-count=1`、`xe-stranded-null-timeouts=1` 对应同一次 hang 的 3 次 `waitForStamp` 超时。

### 2.2 实测复现的同源内核死锁：`18:22:38` Watchdog 超时重启
在运行 `run_live_gpu_v448.sh` 第 4 步 `test_audit_fixes` 期间（`18:21:51`），系统于 `18:22:38` / `18:23:18` 触发两次 `WindowServer` `userspace_watchdog_timeout` 并于 `18:24` 重启。堆栈证据（[WindowServer-2026-12-23-182238.ips](file:///Library/Logs/DiagnosticReports/WindowServer-2026-12-23-182238.ips)、[WindowServer_2026-12-23-182241_123456deMacBook-Pro.userspace_watchdog_timeout.spin](file:///Library/Logs/DiagnosticReports/WindowServer_2026-12-23-182241_123456deMacBook-Pro.userspace_watchdog_timeout.spin)）确认：
- **非 `258` `v4.48` 导致**：`test_audit_fixes [9557]` 的 4 个线程与 `WindowServer [216]` 主线程、`IntelAccelerator [2268]`、`IOServiceTerminateThread [111]` **全部阻塞在 `kernel mutex 0x58e2cb6a2b7280a9`**，持有者为 **`Codex (Aperitif) [1071]` 线程 `0x15da7` (`89511`)**（运行的是在线 `255` `v4.47`）。
- 线程 `0x15da7` 停留在 `IOAcceleratorFamily2` → `AppleIntelTGLGraphics` 的 `waitForStamp` 路径，等待 **`stampIdx=32`**（`stamp 379560`, `gpu_stamp=379559`）。
- 因为这次没有其他 channel（如 `channel 1`）同时被信号，`restart_channel()` 每约 5 秒无限循环打印 `GPURestartSkipped stampIdx=32 type=2: no channel associated with stamp_idx 32 (type 2)` 且不释放互斥锁，最终饿死 `WindowServer` 40 秒触发 watchdog 重启。
- **结论**：`17:46:39` 与 `18:22:38` 属同一个 `stampIdx=32`（无 channel 关联导致 `restart_channel` 跳过）的内核级隐患；`17:46:39` 靠同时信号了 `channel 1` 侥幸恢复，而 `18:22:38`（在测试与 `Codex`/`Safari` 并发 GPU 负载下）仅信号了 `stampIdx=32`，暴露出无限活锁。

---

## 三、Step 3：`libv9mtlinitfix.dylib` (`v4.48`) — 修复 `encodeSignalEvent` 混合 `Managed + Private` 遗漏

- 源码：[queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/mtlinitfix/source/queue-candidate.m)（源自 `255`；原文件宏仍为 `"v4.44"`，本次升为 `"v4.48"`）
- 改动：
  1. 修复两处 `encodeSignalEvent` 路径的 `managed_signal_crit` 条件（原 `255` 行 `2237–2240` 与 `2265–2268`）：
     从 `(snap.has_overflow_managed_write != 0) || (snap.managed_count > 0 && snap.has_private_write == 0)`
     改为 `(snap.has_overflow_managed_write != 0) || (snap.managed_count > 0)`，与 `flush_dependency_tail` 对齐；
  2. 保留 `drain_rcs_samecb` 与 `drain_rcs_managed_fallback` 中 `has_private_write == 0` 门控（确保混合 CB 走 4x4 `syncTex` 路径，不会漏刷 `Private` 写入）；
  3. 在 `is_forced_env()` 中新增 `V9MTL_V448_FORCE` 以便隔离验证。
- 产物与校验：
  - [libv9mtlinitfix.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/stage/libv9mtlinitfix.dylib)：`119856` bytes，SHA-256 `3246875730d60f4bfd2535decdb1856b3d95ccc63475b483894d9f3796969295`
  - 签名：`org.local.k3502za.v9mtlinitfix`，`codesign --verify --strict` 通过；导出符号与 `255` 完全一致。
- 离线单元测试（A/B 对照 + `ASan+UBSan`）：[test_mtlinitfix_v448_unit.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/tests/test_mtlinitfix_v448_unit.m)
  - `255` 对照组：在冷却期内，Mixed `Managed+Private`（lazy 与 eager）均出现 `signal_drains=0 bypasses=0 throttled=1 synctex=0`（精确复现漏刷）；
  - `258` `v4.48`（`-O2` 与 `ASan+UBSan`）：Case A/B/C/D/G 全部旁路冷却并经 `syncTex` 完成刷新（`signal_drains=1 bypasses=1 throttled=0`），Case E 纯 `Private` lazy 保持零 BCS（`lazy_skips=1 bcs_drains=0`），Case F 纯 `Private` eager 保持非关键限流。
- 隔离态 live GPU 验证（日志：[live_gpu_v448.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/logs/live_gpu_v448.log)）：
  - `test_v448_mixed_live_gpu`（`255` vs `258` A/B）：纯 `Private` 60 CB 均 `bcs_delta=0`（零额外开销）；混合 `Managed+Private` 20 CB 均 `bcs_delta=20 bad_pixels=0`；4.81s 持续提交 `545` / `538` CB 均 `sync_failed=0 noncrit_throt=0`（约 112–113 CB/s，未达真实 120/s 触发阈值，冷却期行为已由上述单元测试验证）。
  - `244` `metal_smoke`（`RESOLVE_HEAP=0/1`）：均 `METAL_SMOKE_PASS`（`drains=16 guard_failed=0`）。
  - `244` `test_mtl_rcs_ccs_sync`：`SUMMARY: failedCases=0/20`（`20_SplitCB_ZeroBCS_Check: dBcs=0 dSplit=60 dThr=0 PASS`）。
  - `244` `test_v444_live_gpu`（前次运行）：`T1` `dDrains=120`（因 `v4.47+` 已按设计恢复 Managed `IOSurface` 主动刷新，与旧 `v4.44` 断言 `== 0` 不同）。
  - `244` `test_audit_fixes`：`[P0-3]`、`[P0-3b]`、`[P1-1]`、`[P1-2a..d]` 全部 PASS；`[P1-4]` 因上述 `Codex [1071]` `stampIdx=32` 内核互斥锁活锁重启而中断，未继续在实时桌面上重跑压测。

---

## 四、原子部署、验证与回滚

- 部署脚本：[install_258_userland.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/deploy/install_258_userland.py)（`--mode dry-run` 已通过，确认当前在线哈希均匹配 `255`）
- 校验清单：[stage_manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/stage/stage_manifest.json)、[SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/stage/SHA256SUMS.txt)
- 备份目录（`apply` 时自动写入）：`/Library/Application Support/K3502ZA-DockAndMtlFix-20261223/`

部署与验证命令（需手动执行，脚本不会自动重启 Dock 或应用）：
```zsh
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/deploy/install_258_userland.py" --mode apply
killall Dock
lsof -p $(pgrep -x Dock) | grep -E 'libv9|libxedrv'
```
预期：`Dock` 同时映射 `libv9av1_autoload.dylib` 与 `libv9hdr10sync.dylib`，且**不映射** `libv9mtlinitfix.dylib`。

独立禁用 Dock `hdr10sync`（无需回滚文件）：
```zsh
touch /tmp/v9hdr10-dock-disable && killall Dock
# 或持久化：
sudo touch /Library/GPUBundles/v9hdr10-dock-disable && killall Dock
```

字节级回滚至 `255`：
```zsh
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/258-DockRenderBox与174639排查及修复-20261223/deploy/install_258_userland.py" --mode rollback
killall Dock
```
