# 日用 v9 环境下 AV1（8-bit / 10-bit、最高 4K）纯用户态硬件解码验收报告

- **验收日期**：2026-12-01
- **硬件平台**：ASUS VivoBook K3502ZA（Intel Core i5-12500H / Alder Lake-P Iris Xe `8086:46A6`）
- **运行基线**：内置日用基线 `ASUS-K3502ZA-20261130-v9`（macOS Tahoe 26.7.1 / `25G241`，`AppleIntelTGLGraphics.kext` + `NootedGreenK3502ZASingleELV9k.kext`，Metal 2、120Hz OLED、原生 OpenGL 4.1、H.264/HEVC 硬解、S0ix 全部正常在线）
- **内核 / EFI / U 盘改动**：**零改动**（未修改 `01-当前已验证基线/`、内置 EFI、NVRAM 或 `/Volumes/OC` U 盘）

---

## 1. 技术方案与核心架构

无需卸载 `NootedGreen`、无需替换显卡内核驱动、无需重启，完全在日用 v9 下以**纯用户态 Vulkan Video ICD**驱动原厂 `AppleIntelTGLGraphics.kext` 的 `VCS0`（`0x101`）AVP 硬件管线：

```text
VideoToolbox / vt_probe
  └─ libixdec_10bit.dylib (VideoToolbox 解码插件，支持 8-bit '420v' 与 10-bit 'x420')
       └─ libavcodec.62.dylib (FFmpeg 8.0 Vulkan Video AV1 OBU/DPB/Tile 解析器)
            └─ libv9vulkan_av1.dylib (本项目纯用户态 Gen12 AVP Vulkan Video ICD)
                 ├─ v9_vk_icd.cpp      : 极简 Vulkan Video ICD 接口与 DPB/DMV/CDF 缓冲管理
                 ├─ v9_avp_gen12.cpp   : Gen12 AVP_* 硬件指令生成 + 默认 CDF 初始化 + Tile-Y 反平铺
                 └─ v9_vcs.c           : IOAccelVideoContext(0x101) 提交 + 0x8200 (CodecHAL) 64 位重定位
                      └─ AppleIntelTGLGraphics.kext (VCS0 0x1c0000 硬件执行)
```

### 关键工程问题与根因解决记录
1. **`AVP_PIPE_MODE_SELECT` `DW1 = 0x40`**：对照实测通过的 Mesa ANV（GFX120）确认 `DW1` 必须置位 `0x40`（`CodecStandardSelect = AV1`，完整 `DW0..DW1 = 0x71800004 0x00000040`），修复此前 AVP 引擎挂起。
2. **苹果原厂 `IGAccelVideoContext::set_current_resource` 128 项无界数组限制**：
   - 反汇编 `AppleIntelTGLGraphics.kext` 确认 `flags[128]`（`this+0x10f0..0x12ef`）无越界检查且不去重，多 tile 帧若合并在单次提交中超过 150 条重定位会直接覆盖 `this+0x1348`（命令缓冲指针）导致 Kernel Panic。
   - **根治方案**：在 `v9_avp_gen12.cpp` 中按 tile 独立调用 `v9_vcs_submit()`（每 tile 完整执行 Gen12 AVP 指令序列，单次重定位恒定 ≤ 56 条，同时完全兼容多 tile 硬件状态要求），并在 `v9_vcs.c` 入口增加 `n_patches <= 100` 硬熔断保护。
3. **Global Motion `alpha` 精度位移与 `AVP_SEGMENT_STATE DW3`**：将 `gm_params` 的 `alpha` 位移修正为 `>> 1`（`WARPEDMODEL_PREC_BITS(16) - GM_ALPHA_PREC_BITS(15) = 1`），并补全 `AVP_SEGMENT_STATE DW3` 环路滤波/参考帧字段，使含旋转缩放全局运动的帧实现 100% 逐像素一致。
4. **10-bit 像素格式**：`AVP_SURFACE_STATE` 10-bit 使用 `SURFACE_FORMAT_P010 = 13`（配合 `libixdec_10bit.dylib` 输出 `'x420'` / `P010LE`）。

---

## 2. 实机全矩阵验收结果（均在日用 v9 + Metal 2 在线下实测）

所有 7 组校验样本均与 `libdav1d` 软解参考（`.software.framehash`）逐帧比对 SHA-256，外加 4K 90 帧稳态吞吐测试：

| 样本 | 分辨率 / 位深 | VideoToolbox 像素格式 | 逐帧 SHA-256（vs `dav1d`） | 硬件解码耗时 / 吞吐 | 拷贝反平铺耗时 | `recoveryCount` |
|---|---|---|---|---|---|---|
| `four-colors-av1.mp4` | 960×540 8-bit | `0x34323076` (`420v`) | **1 / 1 (100%)** | `4.25 ms`（含建会话） | `0.95 ms` | **0** |
| `bear-av1.mp4` | 320×240 8-bit | `0x34323076` (`420v`) | **82 / 82 (100%)** | **`0.58 ms`**（~1724 fps） | `0.08 ms` | **0** |
| `bear-av1-320x180-10bit.mp4` | 320×180 10-bit | `0x78343230` (`x420`) | **82 / 82 (100%)** | **`0.50 ms`**（~2000 fps） | `0.08 ms` | **0** |
| `av1-1080p-8bit.mp4` | 1920×1080 8-bit | `0x34323076` (`420v`) | **60 / 60 (100%)** | **`3.99 ms`**（~251 fps） | `0.90 ms` | **0** |
| `av1-1080p-10bit.mp4` | 1920×1080 10-bit | `0x78343230` (`x420`) | **30 / 30 (100%)** | **`6.75 ms`**（~148 fps） | `2.44 ms` | **0** |
| `av1-4k-8bit.mp4` | 3840×2160 8-bit | `0x34323076` (`420v`) | **30 / 30 (100%)** | **`13.19 ms`**（~75.8 fps） | `4.99 ms` | **0** |
| `av1-4k-10bit.mp4` | 3840×2160 10-bit | `0x78343230` (`x420`) | **15 / 15 (100%)** | **`24.95 ms`**（~40.1 fps） | `10.56 ms` | **0** |
| `av1-4k-8bit-90f.mp4`（稳态） | 3840×2160 8-bit | `0x34323076` (`420v`) | 90 / 90 帧 `0 dropped, 0 errors` | **`12.49 ms`**（~80.1 fps） | `5.57 ms` | **0** |

> **汇总**：逐帧 SHA-256 校验 **300 / 300 帧（100%）完全一致**；4K 8-bit 稳态纯硬件解码达 **~80 fps**（含 CPU 反平铺端到端 ~55 fps），1080p 8-bit 达 **~251 fps**，1080p 10-bit 达 **~148 fps**，全程 `IntelAccelerator` `recoveryCount` 严格保持 `0`。

---

## 3. 归档产物与校验和

- [libv9vulkan_av1.dylib](libv9vulkan_av1.dylib)
  - SHA-256：`90be81cab6d4928704f1242310bb0f887d95ac1aa7a0a4a571c08edac494e038`
- [libixdec_10bit.dylib](../05-AV1显示隔离/ixdec-10bit/libixdec_10bit.dylib)
  - SHA-256：`0951464436a4de43af3b34b0fac0987cc92f0b02eea4608a573045b8e31c8eaf`
- 核心源码：
  - [v9_vcs.h](v9_vcs.h) / [v9_vcs.c](v9_vcs.c)
  - [v9_avp_gen12.h](v9_avp_gen12.h) / [v9_avp_gen12.cpp](v9_avp_gen12.cpp)
  - [v9_vk_icd.cpp](v9_vk_icd.cpp)
  - MIT 许可 Gen12 硬件命令头：[ref/](ref/)

---

## 4. 后续可推进方向

1. **真实应用 / 播放器接入（日用落地）**：将 `libixdec_10bit.dylib` + `libv9vulkan_av1.dylib` 接入 mpv / IINA / Chromium / QuickTime（通过 `VTRegisterSupplementalVideoDecoderIfAvailable` / VideoToolbox 插件注入或自定义播放器启动器），验证真实 B 站 / YouTube 4K60 AV1 播放与功耗表现。
2. **反平铺与拷贝性能优化**：当前 4K 10-bit 的 Tile-Y CPU 反平铺拷贝约 `10.56 ms`（4K 8-bit 约 `5.57 ms`），可用 AVX2/SIMD 优化 `v9_detile_y_plane` 或通过 IOSurface / Metal blit 进一步把拷贝降至 `< 2 ms`，从而实现 4K60 10-bit 端到端实时硬解。
3. **VP9 硬解（此前已暂缓）**：待 AV1 应用落地稳定后，再基于同一套 `IOAccelVideoContext(0x101)` 框架实现 Gen12 `HCP` VP9 解码。
