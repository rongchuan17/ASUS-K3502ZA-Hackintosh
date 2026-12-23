# 日用 v9 下 `IOAccelVideoContext`（VCS0）直通 Gen12 AV1（AVP）命令实测突破

2026-12-01 15:53–16:00 Asia/Shanghai，实机运行于日用封版基线 `ASUS-K3502ZA-20261130-v9`（Metal 2 + 120Hz OLED + 原生 OpenGL 4.1 + H.264/HEVC 硬解 + `NootedGreenK3502ZASingleELV9k.kext`），零内核改动、零重启。

## 1. `AppleIntelTGLGraphicsVADriver.bundle` 静态复核结论

- 二进制内包含 `MhwVdboxAvpInterfaceGeneric<mhw_vdbox_avp_g12_X>`（Gen12 AVP 底层接口），但仅编译了 `CodechalDecodeAvc` / `Hevc` / `Jpeg` / `Mpeg2`，**不含 `CodechalDecodeAv1` 前端**，因此无法仅靠 plist/开关在苹果自带 VA 驱动中开启 AV1。
- 其向内核提交硬件解码命令的标准路径为 `/System/Library/PrivateFrameworks/IOAccelerator.framework`：
  - `IOAccelDeviceCreateWithAPIProperty(IntelAccelerator, "GVA")` → `IOAccelSharedCreate`
  - `IOAccelContextCreate(shared, 0x100)`（RCS）、`0x101`（**VCS0 Media / AVP**）、`0x102`（VECS）
  - `IOAccelResourceCreate`（`0xec0` 字节参数）+ `IOAccelResourceGetClientShared`（偏移 `+0x100` 为 `res_id`）
  - `IOAccelVideoContextSubmitDataBuffers` + sideband（`0x00020100` 起始、class buffer 描述符、fence `0x00038000`、`0x0200` 结束）+ `IOAccelVideoContextFinishFenceEvent`

## 2. 日用 v9 实机 VCS0 执行 `AVP_PIPE_MODE_SELECT` 验证

- 探针：[vcs_probe.c](vcs_probe.c) 与 [vcs_avp_test.c](vcs_avp_test.c)
- 实测结果（无提权普通用户进程，Metal 2 / 桌面正常运行中）：
  - `ctx[0x100]`、`ctx[0x101]`（VCS0）、`ctx[0x102]` 全部打开成功；
  - 向 `ctx[0x101]` 提交包含 Gen12 AV1 硬件指令 **`AVP_PIPE_MODE_SELECT`（`0x71000003`，5 dwords）** 与 fence `1` 的命令缓冲：
    - `AVP submit=0 flags=0x0 status=0x0`
    - `finishFence(1)=0`
    - `IntelAccelerator` 的 `recoveryCount` 前后均为 `0`（无 GPU 重置）。
- **结论**：日用 v9 正在运行的 `AppleIntelTGLGraphics.kext`（配合 `NootedGreen v9k` 单槽位 EL0 保护）**允许用户态直接向 `VCS0` 提交并执行 Gen12 `AVP_*`（AV1）硬件解码命令**，无需卸载 `NootedGreen`、无需牺牲 Metal 2 / 120Hz / OpenGL 4.1 / S0ix。

## 3. Step A 已实测闭环：`0x8200`（`CodecHAL`）64 位 GPU 重定位 + 100 次压力验证

- 从归档基线 `AppleIntelTGLGraphics.kext` 逆向确认 `IGAccelVideoContext::processSidebandToken` 分派表：`0x8000`（SetFence）、`0x8100`（BatchBufferStart）、**`0x8200`（`process_token_CodecHAL` → `patch_codechal_command_buffer`）**。
- `0x8200` 令牌支持任意 `class[0]` 命令缓冲偏移的 64 位 PPGTT 地址重定位（每条 5 dword：`e[0] = (dw_off << 5) | (is_write << 4) | (type=0 << 1) | 1`，`e[1] = res_id`，`e[2] = byte_offset`，`e[3..4] = 0`，尾项 `0` 结束）。
- 实机运行 [vcs_reloc_test.c](vcs_reloc_test.c)（连续 100 次向日用 v9 的 `VCS0` 提交 `AVP_PIPE_MODE_SELECT` + `MI_STORE_DATA_IMM` 写回不同偏移魔数）：
  - **`100x AVP+MI_STORE_DATA_IMM stress test: 100/100 passed`**
  - **`exit=0`**，**`recoveryCount=0`**。

## 4. 下一步（Step B）：构建日用 v9 原生 `AVP` AV1 硬解器

1. **里程碑 B1（首帧出画）**：基于 `IOAccelVideoContext(0x101)` + `0x8200` 重定位，实现 Gen12 `AVP_*` 命令生成（对照 Mesa `genX_video.c` / Intel `mhw_vdbox_avp_hwcmd_g12_X.h`）与 Tile-Y 反平铺，在日用 v9（Metal 2 运行中）对 `four-colors-av1.mp4`（960×540 单关键帧）实现 100% 逐像素对齐 `dav1d`。
2. **里程碑 B2（多帧参考 + 8/10-bit + VideoToolbox 插件）**：补齐 7 槽位参考帧管理、P010 10-bit 与 VideoToolbox 插件封装（`libv9av1.dylib`），在日用 v9 下复测 `bear-av1.mp4`、`bear-av1-320x180-10bit.mp4`、1080p 与 4K 全矩阵。
