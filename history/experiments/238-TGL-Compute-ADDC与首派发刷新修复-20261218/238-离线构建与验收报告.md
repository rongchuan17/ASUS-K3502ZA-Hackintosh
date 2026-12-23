# 238 - TGL Compute ADDC 子寄存器与首派发刷新修复（Xe v29 离线构建与验收报告）

- **日期**：2026-12-18
- **基线来源**：`229-v26全栈减负降耗两阶段构建与验收-20261217`（`libxedrv.dylib v28-v26`，SHA-256 `f46821b0be842a215d63b5699fd49f1775b8b048ab6a700143bda08eb287b950`；Bundle 摘要 `12b7fa8e890be535cf63a73f41487b90d644e6db772986510a69831233e27120`）
- **改动范围**：**纯用户态单组件**（仅 `libxedrv.dylib v28 → v29` + 暂存重签 `AppleIntelTGLGraphicsMTLDriver.bundle`）；零内核/EFI 改动，零修改 `libv9mtlinitfix.dylib` / `libv9hdr10sync.dylib`，且当前**尚未写入 `/Library/GPUBundles`**。

---

## 1. 修复的两项根因（均经硬件实测 + 反汇编实证）

1. **Fix 1（Gen12 `libigc.dylib` `addc/subb` 非零目标子寄存器进位丢失，波及 SIMD8 与 bias/残差融合 SIMD16）**
   - 2020 版 `libigc.dylib` 编译 `MPSNDArray` `ndArrayConvolution2D` 时，对 `k / KW` 64 位无符号除法生成 `addc (1|M0) rD.N<1>:ud, rS.0, rX {AccWrEn}`（`N != 0`，如 `plain SIMD8` 的 `r5.2`、`conv+bias SIMD16` 的 `r121.5`、`conv+residual SIMD8` 的 `r5.4`）。
   - 在 Alder Lake Xe-LP EU 实测验证：`N != 0` 时进位不会写入 `acc0.0`，紧随其后的 `mov rT.0, acc0.0` 读到前一条 `mach {AccWrEn}` 残留值，导致非 2 的幂 `KW` 卷积（如 `3×3`）丢弃 4 个正交邻域权重。
   - **修复实现**（[xe_compute_fix.h](source/xe_compute_fix.h) `xe_patch_gen12_addc_subreg`）：Hook `-[MTLIGComputePipelineState storeCompilerOutput:]`，校验驱动 `LC_UUID` (`2B849E57-AC6A-3216-A67B-38E080603585`) 后，在确认 `src0Reg.0` 已死（由紧邻 `mach (1|M0) rS.0 {AccWrEn}` 产出或紧随其后被 `mov rS.0, acc0.0` 覆盖）且 `rD.N` 仅被单个无谓词 `mov` 消费时，原地将 `addc/subb` 目标与下游 `mov` 源重定向为 `rS.0`（支持全部 9 种 Gen12 压缩 `mov` 编码与非压缩 `mov`）。零代码长度变化、零分支偏移变化，完整保留 SIMD8/16/32 性能。

2. **Fix 2（串行 Compute 首条 Dispatch 漏发后置 `PIPE_CONTROL` + 缺 Gen12 `HDC Pipeline Flush`）**
   - `AppleIntelTGLGraphicsMTLDriver` v16.0.0 的 `ChalExecuteKernel` (`0x2cc77..0x2cc8d`) 在首条 dispatch（或 `sampleCountersInBuffer` 后）将 `packet->flushMode` 由 `3`（post-flush）覆写为 `2`（pre-flush），而首次 preamble 已跳过 pre-flush 分支，`BuildGen8CommandBuffer` (`0x38be9`) 检查 `flushMode == 3` 为假而跳过后置 `AddPipeFlushCmd`，导致串行编码器 `disp #0` 与 `disp #1` 之间无任何 `PIPE_CONTROL`（实测多层 `MPSGraph` 约 40%–60% 读到全 0 或残缺张量）。
   - 同时驱动发出的计算 `PIPE_CONTROL`（`0x001044a0 / 0x001010a0 / 0x00000480`）均缺失 Gen12 刷新 `send.dc1` 所需的 Bit 9（`HDC Pipeline Flush = 0x200`）。
   - **修复实现**（[xe_compute_fix.h](source/xe_compute_fix.h) `xe_fix_compute_pipe_controls_buf`）：Hook `MTLIGAccelComputeCommandEncoder` 的 3 个 `dispatch*` 方法，在可写命令流中将上述 3 类 `PIPE_CONTROL` 原地升级为 `0x001046a0 / 0x001012a0 / 0x001006ac`，并在串行编码器发出 `GPGPU_WALKER` 但末尾无 `PIPE_CONTROL` 时追加标准 6-dword `AddPipeFlushCmd` (`DW1 = 0x001046a0`，写入 `scratchAddr + 0x10`)。

3. **安全护栏与环境变量开关**
   - 驱动 `LC_UUID` 指纹校验：仅匹配 `2B849E57-AC6A-3216-A67B-38E080603585` 时启用；
   - `XE_DISABLE_ADDC_FIX=1`：关闭 Fix 1；
   - `XE_DISABLE_COMPUTE_PC_FIX=1`：关闭 Fix 2；
   - `XE_COMPUTE_FIX_LOG=1`（或 `XE_LOG=1`）：开启详细日志；
   - 导出 C 统计接口 `xedrv_get_compute_fix_stats(...)`，保持原 v28 全部导出符号与 ABI 100% 兼容。

---

## 2. 离线构建与产物指纹

| 产物 | 路径 | SHA-256 / 摘要 | 校验结果 |
|---|---|---|---|
| 新版 `libxedrv.dylib v29` | `build/libxedrv.dylib` | `62d0d28fbdb870504ab310998f3dfda65e852b542f1f6cf6f4e4e47de096bd3b` | `LC_UUID` `DFD94872-12D4-3319-83B8-16265359D787`，`codesign --verify --strict` PASS |
| 暂存 GPU Bundle (`v29`) | `deploy/stage/AppleIntelTGLGraphicsMTLDriver.bundle` | 树摘要 `9173a6dae0220d803152eba7f9e81e048069f25415219bfadf358038c5ac85e3` | `codesign --verify --strict --deep` PASS；主二进制 `__TEXT/__text` 40,020 行字节级一致，`LC_UUID` 未变 |
| 线上原版 Bundle (`v26`) | `/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle` | 树摘要 `12b7fa8e890be535cf63a73f41487b90d644e6db772986510a69831233e27120` | `preflight` 确认为纯净未改动 v26 |

---

## 3. 验收测试结果

### 3.1 离线双模回归与单元测试（`tests/test_xe_v29_offline.py` → `tests/xe_v29_offline.log`）
- **11 / 11 PASS**（`-O2` 与 `ASan+UBSan` 双模，零告警、零 UB、零泄漏）：
  - 原 `v28` 全量回归：`xe/mock77`、`xe/fail77`、`xe/zero92`、`xe/v28_extra` × (`O2`, `ASAN_UBSAN`) = **8 / 8 PASS**；
  - 新增 `xe/v29_computefix` × (`O2`, `ASAN_UBSAN`) = **2 / 2 PASS**（含 11 项正向用例覆盖全部 9 种压缩 `mov` 与 `subb`、6 项对抗/负向护栏用例、4,000 次随机截断 fuzz、6 项 `PIPE_CONTROL` 边界用例、3 项 `LC_UUID` 校验）；
  - 真实 GEN12 二进制 IGA 闭环验证：`xe/v29_iga_roundtrip` = **1 / 1 PASS**（5 份真实内核二进制中 4 份失败二进制均精准重写为 `.0` 且 `libigc` IGA 零错误反汇编，1 份正常二进制零字节修改）。

### 3.2 真机 GPU 验收（`tests/test_xe_v29_live_gpu.py` → `tests/xe_v29_live_gpu.log`）
通过直接 `#include "xe_compute_fix.h"` 的零侵入 shim 在现行 CCS6 + v26 系统上实测：
- **10 套探针 / 118 项检查**：修复前 **36 PASS / 82 FAIL** → 修复后 **118 PASS / 0 FAIL (100%)**，所有探针 `uuid_ok=1`、`addc_skipped=0`；
- **`probe_ml_end2end`（MiniRetinaFace + MiniRFDN + 64×64）连续 20 次压测**：**20 / 20 PASS**；
- **环境变量开关验证**：`XE_DISABLE_ADDC_FIX=1`（`addc_patched=0` 精确退回基线）与 `XE_DISABLE_COMPUTE_PC_FIX=1`（`pc_upgraded=0 pc_appended=0`）均 PASS；
- **GPU 遥测**：全程 `xe-rec-resets` / `xe-wake-timeout-count` / `xe-gpu-reset-diag-count` **零新增**。

### 3.3 原子切换与一键回滚演练（`deploy/apply_or_rollback_xe_v29.py`）
- `simulate`：**PASS**（APFS `renamex_np(RENAME_SWAP)` 正向切换 `v26 → v29` + 反向回滚 `v29 → v26` 字节级校验通过）；
- `preflight`：**PASS**（本地暂存 v29 与线上纯净 v26 均校验通过）。

---

## 4. 后续安装与回滚命令（等待用户确认后执行）

- **安装（原子切换，自动保留 v26 完整备份于 `/Library/Application Support/K3502ZA-XE-V29-20261218/`，新启动应用如 Geekbench 7 无需重启即生效）**：
  ```bash
  sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/238-TGL-Compute-ADDC与首派发刷新修复-20261218/deploy/apply_or_rollback_xe_v29.py" apply
  ```
- **一键回滚到 v26（字节级原子恢复）**：
  ```bash
  sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/238-TGL-Compute-ADDC与首派发刷新修复-20261218/deploy/apply_or_rollback_xe_v29.py" rollback
  ```

---

## 5. 真机安装与 Geekbench 7 Metal 实战验收（2026-12-18 13:47）

- **安装方式**：通过 `deploy/apply_or_rollback_xe_v29.py apply` 完成原子切换，未重启系统，原版 v26 Bundle 留存于 `/Library/Application Support/K3502ZA-XE-V29-20261218/`。
- **原生无注入测试**（`tests/xe_v29_postinstall_native.log`）：118/118 PASS + `probe_ml_end2end` 20/20 PASS。
- **Geekbench 7.1.2 Metal 真机结果**（[7809.pdf](file:///Users/a123456/Documents/7809.pdf)，https://browser.geekbench.com/v7/gpu/518096 ，存档：`acceptance/geekbench7-7809-acceptance.json`）：
  - **总分**：`1,240` → **`7,809`**（**6.30× / +529.8%**，11 项几何均值 `7808.78` 精确吻合）；
  - **`Face Tracking`**：`0`（校验失败）→ **`11,597`**（`14.4 images/sec`）；
  - **`Super Resolution`**：`0`（校验失败）→ **`19,813`**（`36.6 Kimages/sec`，全场最高单项）；
  - 其余 9 项全数正常通过校验（`Background Blur 11,969`、`Horizon Detection 8,636`、`Photo Filter 8,473`、`RAW 7,970`、`Video Filter 6,827`、`Path Tracer 6,116`、`Particle Physics 5,491`、`Feature Matching 4,929`、`Fluid Simulation 3,632`）；
  - **GPU 遥测**：整轮跑分期间 **`xe-rec-resets` 新增 0**、**`xe-wake-timeout-count` 新增 0**、**`xe-gpu-reset-diag-count` 新增 0**，跑完即回落 `Device Utilization % = 0%`、`fBusyCount = 0`。
