# ASUS K3502ZA · `libv9mtlinitfix.dylib v4.44`（信号事件懒刷新与 SkiaGraphite 降耗）验收报告

- **日期**：2026-12-20
- **工作目录**：`244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/`
- **当前线上基线**：`ASUS-K3502ZA-20261218-v28`（`NootedGreenK3502ZAV27Perf1.kext` + `libv9hdr10sync.dylib v4.8` + `libv9mtlinitfix.dylib v4.43` + `libxedrv.dylib v29`）
- **基线保护**：全程未改动 `01-当前已验证基线/`、内置 EFI、外置 U 盘或线上 `/Library/GPUBundles/`；待确认后可通过 `deploy/deploy_mtl_v444.py` 一键原子切换与字节级回滚。

---

## 1. 根因与修复设计

- **根因**：`SkiaGraphite`（Dawn Metal）在每个渲染 CommandBuffer 末尾调用 `[cb encodeSignalEvent:sharedEvent value:serial]` 推进时间线，且渲染目标常为 `IOSurface`（Intel TGL 驱动上为 `MTLStorageModeManaged`）。`v4.43` 在 `hook_encodeSignalEvent` 中无条件执行 `drain_rcs_samecb()` 并因 `managed_signal_crit=true` 绕过 `120/s` BCS 速率保护，导致每帧纯 RCS 渲染都被硬塞入 1 个 4×4 `syncTex` 虚拟 RenderPass + 1 笔合成 BCS `synchronizeResource:` 提交。
- **修复（`v4.44` · [mtl-v443-to-v444.diff](deploy/mtl-v443-to-v444.diff)）**：
  1. `drain_for_signal_event` 对 `ENGINE_RCS` 默认走零 BCS 快路径（不注入虚拟 RenderPass / BCS 提交，同时保留 `s->engine == ENGINE_RCS` 与 `s->has_rcs_write` 以兼容同 CB 后续 Compute 及同队列 SplitCB）；对 `ENGINE_CCS` 保持急切 `drain_ccs_samecb`，对无编码器的 signal-only CB 保持 `is_signal_only=1`。
  2. `sync_samecb_engine_transition_checked` 在真正进入 `computeCommandEncoder*`（`ENGINE_CCS`）且 CB 曾调用 `encodeWaitForEvent`（`has_ev_wait=1 && has_ccs_ev_drained=0`）时，于事件等待之后、Compute 之前按需执行 1 次 4×4 `syncTex` `RCS → BCS` 刷新，并置位 `has_ccs_ev_drained=1`（再次 `encodeWaitForEvent` 时清零）。
  3. 保留应急/对照开关 `V9MTL_EAGER_SIGNAL_RCS_DRAIN=1`（可单进程回切 `v4.43` 急切模式），全部 19/19 导出符号与链接依赖（零 `QuartzCore`/`OpenGL`）与 `v4.43` 字节级一致。

---

## 2. 产物指纹与 ABI 核验

| 项目 | 值 |
|---|---|
| 产物路径 | `244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/libv9mtlinitfix.dylib` |
| SHA-256 | `0ab347994900a16cb0101c495feac73b5465c48e1183f3b88060fdc51423931f` |
| Mach-O UUID | `E6CA8231-50EA-38DC-B072-7F2EE71DC2E3` |
| 代码签名 | `codesign --verify --strict` PASS（identifier `org.local.k3502za.v9mtlinitfix`） |
| 导出符号 / 依赖 | 19/19 与 `v4.43` 完全一致；`otool -L` 零新增依赖 |

---

## 3. 全量验证结果

### 3.1 离线单元测试（[metal_v444_offline.log](tests/metal_v444_offline.log)）
- **19 / 19 PASS**（`-O2` + `ASan+UBSan` 全覆盖 + `v444_lazy_sync` 额外加测 `TSan`）：
  - `cross`、`host`、`transition_source_4352`、`dependency`、`floors`、`threads`、`queue`、`boundary` 全部双模 PASS；
  - `v444_lazy_sync`（`-O2` / `ASan+UBSan` / `TSan`）：验证纯 RCS `encodeSignalEvent` `0` BCS 注入、同 CB 后续 Compute 仍刷新、纯 CCS / SplitCB `0` 注入、`encodeWaitForEvent + Compute` 按需刷新与去重、`signal_only` 保持、`V9MTL_EAGER_SIGNAL_RCS_DRAIN=1` 回切，全部 PASS。

### 3.2 真机 GPU 正确性与联合回归（[live_gpu_suite.log](tests/live_gpu_suite.log)）
通过 `V9MTL_INITFIX_DISABLE=1 V9MTL_V444_FORCE=1 DYLD_INSERT_LIBRARIES=...` 隔离加载 `v4.44`（零双重 Hook，`dladdr` 核验命中候选库）：
- `test_v444_live_gpu`：**ALL PASS**
  - `[T1]` 120 帧纯 RCS `IOSurface + encodeSignalEvent`：`dDrains = 0`、`badCpuPx = 0`（CPU `IOSurfaceLock` 回读全像素无错）
  - `[T2]` 跨队列 `MTLSharedEvent` 重渲染 → Compute（25 轮）：`fail = 0/25`（消费侧精确触发 25 次 `RCS→BCS` + 25 次尾部 `CCS` 刷新）
  - `[T3]` RCS 之后 50 笔流水线纯 CCS：`bad = 0`、`dDrains = 0`
- `metal_smoke`（`V9MTL_RESOLVE_HEAP=0` & `1`）：**2 / 2 PASS**（`depth_installed=1 guard_failed=0 drains=16 odd33x19=ok`）
- `test_mtl_rcs_ccs_sync`：**20 / 20 PASS**（`failedCases=0/20`，含 `15_X1` 0/12、`16_X2` 0/10、`18_SignalOnly` 0/12、`19_PresentDrawable` 3/3、`20_SplitCB_ZeroBCS_Check` `fail=0/30 dBcs=0 dSplit=59`）
- `test_audit_fixes`：**14 / 14 PASS**（`AUDIT_SUMMARY failedCases=0`，含 `P0-3/3b` 0 泄漏、`P1-1` 0/30、`P1-2a/b/c` 全 0 错像素、`P1-2d` 1 ms 无死锁、`P1-4` 7 项 YUV/VertexTex 全 0/20）
- 联合 `libv9hdr10sync.dylib v4.8` 跨进程 `CALayer` 竞态（`test_xproc_calayer_live --mode=autoload --iters=50`）：**`LIVE_XPROC_CALAYER_ALL_PASS`**（Mode 0 `BGRA sRGB-View Render+SignalEv+CATx` `0/40` 撕裂、总计 `total_torn=0/100`、`timeouts=0`）。

### 3.3 真机 120 Hz `v4.43` vs `v4.44` 交错 A/B 实测（[v443_vs_v444_ab.json](benchmarks/v443_vs_v444_ab.json)）
3 轮正反交错 × 360 帧 @ 120 Hz（`1440×900` `IOSurface` 渲染 + `MTLSharedEvent` `encodeSignalEvent`），全程 `recoveryCount = 0`：

| 指标（3 轮交错中位数） | 线上 `v4.43` | 候选 `v4.44` | 变化幅度 |
|---|---:|---:|---:|
| **BCS (Blitter) 提交数** | `1,131` | **`30`** | **−97.3%** |
| **独立 BCS ForceWake (`bcs_iso`)** | `773` | **`26`** | **−96.6%** |
| **RCS 提交数** | `780` | **`372`** | **−52.3%** |
| **内核 `single_el_blocks`** | `1,850` | **`453`** | **−75.5%** |
| **内核 `async_defers`** | `1,335` | **`490`** | **−63.3%** |
| **GT 频墙 (`gt_cur_floor_mhz`)** | `1050 MHz` | **`450 MHz`** | **−57.1%** |
| **GT 功耗 (`GT W`)** | `4.61 W` | **`2.31 W`** | **−49.9% (−2.30 W)** |
| **整机封装功耗 (`PKG W`)** | `14.96 W` | **`10.24 W`** | **−31.6% (−4.72 W)** |
| **封装温度 (`PkgT`)** | `72 °C` | **`65 °C`** | **−7 °C** |
| **应用 CPU 总耗时** | `265.7 ms` | **`238.1 ms`** | **−10.4%** |

---

## 4. 原子安装与一键回滚

离线模拟与线上只读预检均已通过（`simulate` + `preflight` PASS）：
- **原子安装**（无需重启系统，重开 Codex / 浏览器即生效；自动备份 `v4.43` 至 `/Library/Application Support/K3502ZA-MTL-v444-20261220/libv9mtlinitfix.dylib`）：
  ```bash
  sudo python3 244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/deploy/deploy_mtl_v444.py apply
  ```
- **一键回滚到 `v4.43`**（字节级恢复）：
  ```bash
  sudo python3 244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/deploy/deploy_mtl_v444.py rollback
  ```
