# 245 孤立显存池上限收敛（`NootedGreenK3502ZAV28OrphanCap.kext` / `XE-ORPHANCAP`）部署记录与重启验收说明

- 日期：2026-12-20 00:36 CST
- 目标硬件与基线：ASUS K3502ZA（i5-12500H / Intel Iris Xe ADL-P），基于 `v28` 基线（`NootedGreenK3502ZAV27Perf1.kext`）与同日实装验证通过的 `libv9mtlinitfix.dylib v4.44`（[244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220](../244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/)）。
- 状态：**已完成内置 EFI 部署及重启实机验收（PASS）**；`01-当前已验证基线/` 与外置急救 U 盘（`44850DE5-5A93-43B2-AAC9-C455AF6047E4`）均未改动（待用户决定是否封版）。

## 1. 根因与机制

1. `NootedGreen` 的 `XE-NOORPHAN` 为避免 Tahoe 下 `IOAccelOrphanedMemoryPool::unorphanIt` 的 `"corrupt list"` 内核崩溃，将 `IOAccelOrphanedMemoryPool::getMemory()` 固定返回 `nullptr`（导致 `orphanedReusableSysMemoryHitRate = 0`）。
2. `IOGraphicsAccelerator2::start` 初始化可复用 SysMemory 孤立池时，传入默认配额 `maxBytes = hw.memsize / 4`（本机 40 GB 内存下高达 **10 GB**）与超时 `timeout = 0x12c0`（`4800 × 250 ms = 20 分钟`）。在 SkiaGraphite / Chromium / Electron 等频繁分配并销毁大表面/缓冲区的负载下，已结束但不可复用的 `PURGE=V` 虚拟映射会在池中囤积 3–4.4 GB 长达 20 分钟，同时导致 `IOAccelStatistics2` 中 `inUseSysMemoryBytes = gartUsedBytes - (reusable + nonReusable)` 发生 64 位无符号下溢。
3. **本变更（`XE-ORPHANCAP`）**：
   - 在 `XE-NOORPHAN` 成功挂载且未设置 `-ngreennoorphancap` 时，对 `IOAccelOrphanedMemoryPool::init(IOGraphicsAccelerator2*, unsigned long long, unsigned int)`（`__ZN25IOAccelOrphanedMemoryPool4initEP22IOGraphicsAccelerator2yj`，14 字节纯位置无关无分支函数序言）挂载 `wrapOrphanInit`。
   - 策略（[ASUSOrphanPoolCapPolicy.hpp](source/ASUSOrphanPoolCapPolicy.hpp)）仅收敛 SysMemory 池参数：`maxBytes -> 0`，`timeout -> 120`（`30 s`）；对 VidMemory 池（`maxBytes == ~0ULL, timeout == 0`）原样放行。
   - 依赖 Apple 原生 60 秒定时器 `IOAccelOrphanedMemoryPool::pruneReusableOrphanedMemory()`，先检查 `map->testEvent()` 确认 GPU 栅栏已完成后再安全释放孤立映射，**不修改任何链表或锁逻辑**，不接触任何仍在 GPU 执行中的缓冲区。
   - 通过注册表根属性 `asus-orphan-cap-state` 暴露实装状态（保留既有 `asus-bcs-wake-source-build = "v26-v9bf3-bcs5-ctx2-lean"` 不变）。
   - 紧急开关：可在 `boot-args` 中加入 `-ngreennoorphancap` 立即关闭。

## 2. 产物与校验摘要

| 项目 | 路径 / 目标 | 关键指标 / SHA-256 |
|---|---|---|
| 源码 diff | [v28OrphanCap-from-v27Perf1.diff](deploy/v28OrphanCap-from-v27Perf1.diff) | 仅新增 `ASUSOrphanPoolCapPolicy.hpp` 与 `kern_green.cpp` 40 行，其余 73 个源文件零改动 |
| 离线单测 | [test_orphan_cap.cpp](tests/test_orphan_cap.cpp) / [regression_241_v26.log](tests/regression_241_v26.log) | `ASUSOrphanPoolCapPolicy` 6/6（`-O2` + `ASan+UBSan`）PASS；继承的 `Perf1` + `v26/CCS6` 全套 18 项回归（`-O2` + `ASan+UBSan`）PASS |
| Kext 二进制 | `candidate-build/NootedGreenK3502ZAV28OrphanCap.kext/Contents/MacOS/NootedGreen` | SHA-256 `d0c8ffbdcd66b7d13208a2c05212043cb357c36745f185a563d44fa06453741b`<br>UUID `1C743F40-A11E-3683-AF32-4DDAD315F47C`<br>告警数 `284`（与 `V27Perf1` 完全一致，0 新增告警）；`nm -u` 100% 一致；`codesign --verify --strict --deep` PASS |
| EFI `config.plist` | 内置 `disk0s10:/EFI/OC/config.plist` | SHA-256 `04a41b0b15e30d2791dc507d6e8dfb792313714bb3a92f86e3bf6ce6eb871ea3`<br>相对 `V27Perf1`（`9c3846a6...`）仅改动 `Kernel/Add[30].BundlePath` 一处，`boot-args` 零改动；`plutil -lint` OK；`ocvalidate 1.0.7` 与 `v25.oclog` 逐行一致（仅 4 条既有 `HideVerbose` 提示） |
| 离线模拟与实装 | [simulate.log](deploy/simulate.log) / [install.log](deploy/install.log) | 内置 `disk0s10`（`DiskUUID 9C84351A-3C37-40DE-897C-8AA97861A58B` / `VolUUID 2B12A68D-CDC7-3F44-905E-9C9791693824`）预检 → 原子写入 → 卸载 → 只读重挂载回读校验全部 PASS，已卸载 |

## 3. 回滚方案（多层保护）

1. **一键回滚至 `V27Perf1`**（`NootedGreenK3502ZAV27Perf1.kext` 与 `config.before-orphancap-20261220.plist` 均完整保留在内置 `disk0s10:/EFI/OC/`）：
   ```bash
   sudo python3 245-孤立显存池上限收敛-v28OrphanCap-20261220/deploy/deploy_orphancap.py rollback
   ```
2. **仅关闭 `XE-ORPHANCAP`**：在 `boot-args` 中加入 `-ngreennoorphancap`。
3. **物理急救 U 盘**：外置 U 盘保持已验证 `v28` 基线（`V27Perf1`）完全未动，可直接引导恢复。

## 4. 重启后实机验收结果（2026-12-20 01:05–01:10 CST，全部 PASS）

完整实测日志见 [tests/reboot_verify_20261220.log](tests/reboot_verify_20261220.log)：

| 核验项 | 实测结果 | 判定 |
|---|---|---|
| Kext 加载身份 | `com.StezzaPilot.NootedGreen (1.0.0)` UUID `1C743F40-A11E-3683-AF32-4DDAD315F47C` | **PASS** |
| `XE-ORPHANCAP` 实装状态 | `asus-orphan-cap-state = "applied origMax=10737418240 origTo=4800 capMax=0 capTo=120 ret=1"` | **PASS** |
| `v28` 基线健康指标 | `recoveryCount = 0`、`asus-bcs-wake-source-build = "v26-v9bf3-bcs5-ctx2-lean"`、`hwp_auto = 1`、`gt_cur_floor_mhz = 450`、`gt_busy_pct = 0`、`rec_801_seen = 0`、`async_hw_waits = 0` | **PASS** |
| 60 秒原生孤立池清扫实测（`test_orphan_sweep_live`） | 主动分配并释放 `64 × 8 MiB`（512 MiB）易失 GPU 缓冲 → 孤立池峰值 `556.9 MiB`（158 项）→ **`t = 60 s` 一键回落至 `0.1 MiB`（2 项）**，`inUseSysMemoryBytes` 同步恢复准确值 `277.0 MiB`（`277.0 + 0.1 = 277.1 MiB = gartUsedBytes`），全程 `recoveryCount = 0` | **PASS** |
| 与 `libv9mtlinitfix v4.44` 联合 GPU 回归 | `test_v444_live_gpu` 全过（`[T1] dDrains=0`、`[T2] 0/25`、`[T3] 0`）；`test_mtl_rcs_ccs_sync` **20/20**（`dBcs=0`）；`metal_smoke`（`RESOLVE_HEAP=0/1`）2/2 PASS | **PASS** |
