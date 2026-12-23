# ASUS K3502ZA 实机 AV1 硬件解码首通验收（v3 显示隔离版）

2026-12-01 15:31–15:33 Asia/Shanghai，macOS Tahoe 26.7.1 (25G241)，测试 U 盘 `/Volumes/OC`（GPT UUID `44850DE5-5A93-43B2-AAC9-C455AF6047E4`），`NMXGPU.kext` v3（UUID `302B150E-927D-387E-9C8D-B9270F503726`，SHA-256 `a36b0967c26606950f9eb356b1d65e181fb117a4a98104572c4bdbdf00353c99`）。

## 1. 内核接管与渲染节点

- 成功从测试 U 盘进入桌面，**v2 黑屏与死机问题已根除**。
- `kern.bootargs` 生效：`nmxintel=1 nmxnofb=1 nmxnovga=1 nmxdrm=2`。
- `nvram nullmoth-last-step`：`attach: AV1 v3 done`。
- `kmutil showloaded`：`com.nullmoth.NMXGPU (1.0.0) 302B150E-927D-387E-9C8D-B9270F503726` 已载入。
- IORegistry：`NMXGPU`（`IOPCIPrimaryMatch = 0x46a68086`，`nullmoth-gpu-display = "headless (nmxnofb)"`）已激活。
- DRM 节点就绪：`/dev/dri/card0`（`0600`）与 `/dev/dri/renderD128`（`0666`）。

## 2. Vulkan Video AV1 队列实测（[实测-queue.txt](实测-queue.txt)）

- 设备：`device=8086:46a6 name=Intel(R) Iris(R) Xe Graphics (ADL GT2)`
- 队列：`queue=0 count=1 flags=0xf video_ops=0x0`；`queue=1 count=2 flags=0x20 video_ops=0xf`（H.264 / VP9 / AV1 均开启）
- `AV1 Main 4:2:0 8-bit`：`status=0 min=16x16 max=4096x4096 reference_slots=9`
- `AV1 Main 4:2:0 10-bit`：`status=0 min=16x16 max=4096x4096 reference_slots=9`

## 3. VideoToolbox 强制 AV1 硬解与逐像素比对（[实测-decode.txt](实测-decode.txt)）

| 样片 | 规格 | 结果 | 逐帧像素校验（对比 `dav1d`） | 备注 |
|---|---|---|---|---|
| `bear-av1.mp4` | AV1 8-bit 320×240 | **通过**（`using_hw=yes`，82/82 帧，0 错） | **82/82 帧 SHA-256 100% 一致** | `2.22 ms/frame decode`，`1.07 ms/frame copy`，`external_memory_host` |
| `four-colors-av1.mp4` | AV1 8-bit 4:2:0 960×540 | **通过**（`using_hw=yes`，1/1 帧，0 错） | **1/1 帧 SHA-256 100% 一致** | Vulkan Video 硬件出帧 |
| `bear-av1-320x180-10bit.mp4` | AV1 10-bit 320×180 | 上游 `libixdec` 拒绝；**补丁版 `libixdec_10bit.dylib` 通过**（`using_hw=yes`，82/82 帧，0 错） | **82/82 帧 SHA-256 100% 一致** | `first_frame_format=0x78343230`（`'x420'` P010），`1.59 ms/帧 decode`，`0.77 ms/帧 copy` |

## 3.1 补丁版 `libixdec_10bit.dylib` 的 1080p / 4K（8-bit & 10-bit）全矩阵实测（[实测-1080p-4k-10bit.txt](实测-1080p-4k-10bit.txt)）

基于 [ixdec-10bit/ixdec_vt.c](ixdec-10bit/ixdec_vt.c) 补齐 `av1C` 10-bit 解析与 `AV_PIX_FMT_P010LE` / `kCVPixelFormatType_420YpCbCr10BiPlanar*`（`'x420'`）输出后，对 `libaom-av1` 生成的 1080p 与 4K 8/10-bit 样片执行 VideoToolbox 强制硬解，并与 `libdav1d` 软解逐帧 SHA-256 比对：

| 样片 | 规格 | 帧数 | 输出格式 | 解码耗时 / 帧 | 拷贝耗时 / 帧 | 逐像素比对（对比 `dav1d`） |
|---|---|---|---|---|---|---|
| `av1-1080p-8bit.mp4` | 1920×1080 8-bit | 60/60（0 错） | `420v` (NV12) | `6.47 ms`（~155 fps） | `2.03 ms` | **60/60 帧 100% 一致** |
| `av1-1080p-10bit.mp4` | 1920×1080 10-bit | 30/30（0 错） | `x420` (P010) | `10.90 ms`（~92 fps） | `3.08 ms` | **30/30 帧 100% 一致** |
| `av1-4k-8bit.mp4` | 3840×2160 8-bit | 30/30（0 错） | `420v` (NV12) | `25.52 ms`（含首帧初始化） | `6.18 ms` | **30/30 帧 100% 一致** |
| `av1-4k-10bit.mp4` | 3840×2160 10-bit | 15/15（0 错） | `x420` (P010) | `64.86 ms`（含首帧初始化） | `11.55 ms` | **15/15 帧 100% 一致** |

## 3.2 多格式扩展与 4K 稳态吞吐实测（[实测-多格式与4K稳态.txt](实测-多格式与4K稳态.txt)）

| 样片 | 格式与规格 | 结果 | 解码耗时 / 帧 | 拷贝耗时 / 帧 | 逐像素比对 |
|---|---|---|---|---|---|
| `av1-4k-8bit-90f.mp4` | AV1 8-bit 3840×2160（90 帧稳态） | **通过**（90/90 帧，0 丢帧 0 错） | **`17.42 ms`（约 57.4 fps）** | `5.28 ms` | 吞吐测速（同规格 30 帧已逐像素通过） |
| `h264-1080p-8bit.mp4` | H.264 8-bit 1920×1080（60 帧） | **通过**（60/60 帧，0 错） | **`1.14 ms`（约 877 fps）** | `3.28 ms` | **60/60 帧 100% 一致** |
| `vp9-1080p-8bit.mp4` | VP9 8-bit 1920×1080（30 帧，`IXDEC_VP9=1`） | **复现已知边界**（出 2 帧后视频引擎挂起，28 错 `-12909`） | `3480.06 ms` | `3453.56 ms` | 失败（确认 ADL-P 与 TGL 一样需保持禁用 ANV VP9） |

## 4. 下一步方向

1. **短中期（仍在当前诊断环境可测，或先切回 v9 恢复日用）**：
   - 如需顺手测高分辨率（1080p/4K）AV1 8-bit 稳定性、或给 `ixdec` 补齐 AV1 10-bit（P010 / `x420`）支持，可在当前已通的 DRM 环境中继续验证。
2. **核心架构决策（日用 Metal 2 与 AV1 硬解如何结合）**：
   - 本次是在**关闭 NootedGreen（无 Metal）**的诊断模式下，由 `NMXGPU` 独占接管 `8086:46A6` 跑通了 AV1 硬解。
   - **路线 A（日用共存评估）**：探索在保持日用 `v9`（`NootedGreen` Metal 2 + 120Hz OLED + 原生 OpenGL 4.1 + S0ix + H.264/HEVC 硬解）的前提下，是否有轻量方式共享/访问媒体引擎（注意：同一 PCI 设备无法由两个 IOKit 驱动同时独占接管，工程难度高）。
   - **路线 B（完整 `IrisXe-macos-driver` / NMX 显示+图形栈评估）**：在测试 U 盘上进一步评估 NMX 的显示/图形能力，看能否替代或追平 v9 的 120Hz OLED + Metal + OpenGL + S0ix 日用体验（目前上游 NMX 对 Tahoe 的 Metal/显示/睡眠成熟度仍远低于当前 v9）。
   - **随时恢复日用**：拔掉 U 盘重启走内置 EFI 即可 100% 回到 `ASUS-K3502ZA-20261130-v9`（Metal 2 + 120Hz + 原生 OpenGL 4.1 + H.264/HEVC）。
