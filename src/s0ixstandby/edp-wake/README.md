# K3502ZA 内屏 eDP 唤醒修复候选

## 硬件证据

`~/Downloads/ASUS-K3502ZA-Linux-Display-20261028-161046-4a2b10.tar` 中的 EDID、DPCD 与 i915 实测相符。内屏为三星 SDC416E / ATNA56AC01-0，2880×1620 OLED，DDI A / PHY A，四条 HBR3（每条 8.1 Gbps）。Linux 120 Hz 时是 30 bpp。原生 60 Hz 与 120 Hz 都用 586.8 MHz，差异是垂直总行数 3304 与 1652。候选沿用驱动现有面板几何匹配，链路速率和训练交由驱动及面板协商。

15:11 的黑屏对照中，FB0 原生恢复返回成功，驱动随后仍报告 `FB0 is not enabled`。该次恢复出现 DDI 电源域更新失败，并选择 partial modeset。对实际加载的 `B96A8448-9D17-3F78-B76D-15A0B359A9A0` framebuffer 反汇编确认，`hwSetMode` 在 `0x75028` 调用 `hwRegsNeedUpdate`，返回真会进入完整模式设置并经 eDP 分支调用 `LightUpEDP`。活跃链路下保留原生驱动的部分更新行为。[Intel i915 的管线启用和状态位](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/i915/display/intel_display_regs.h)

## 候选实现与验证

- 起点是现有 `3180915c…` NootedGreen 的构建源码，共 40 个文件逐一与原构建清单核对。只改 `kern_gen11.cpp`。启用参数为 `-ngreenasusedpwake`，同时沿用测试版的 `-ngreenfbdpms` 和 `-s0ixgpureset`。
- 启动时核对 framebuffer UUID、符号变体及 `hwSetMode` 调用和分支字节。运行时只在 FB0 处于 Deep Idle（type 7）的 Sleep → Wake 期间，且请求时序匹配面板、读到 pipe A 或 DDI A 未启用时，保留请求中的 `TRANS_CONF` 并要求执行一次原生完整 modeset。新逻辑只读 MMIO，电源、训练和编程仍由原驱动执行。
- 编译、链接、签名、plist 检查均通过，编译无新增告警。新增的 `IOService::getPMRootDomain()` 导入也由本机已经加载的 S0ixStandby 使用。原 kext 可执行文件 SHA-256 `3180915c4b20ee5d0b234bcf88d36562ca441039d620d9e1c57c2f1a49352983`，候选 `16b5ea0526a5d2ceb67c5a8b798d1645553f08e366550987da0d3068e31846fa`，UUID `8A1F6BD6-54AC-3BBD-9D3B-AA78849D1F3F`。

## 实机验收

从测试 U 盘启动，先看内屏、亮度、Metal，检查 `ioreg -d1 -l -w0 | grep asus-edp-wake-fix` 预期为 `armed`。再用上一级目录的 `capture-wake.sh` 做一次 RTC 对照。事件 70 表示进入 Deep Idle 的 FB0 唤醒流程，71/72 记录请求模式设置时的 pipe A 和 DDI A，73 表示请求了完整 modeset（detail 是原生比较结果），74–77 是原生调用返回后的 pipe A、DDI A、AUX 和 DDI 状态。最终以屏幕可用和能操作桌面为准。

测试配置使用单独的 `NootedGreenEDPWake.kext` 路径。回退时恢复测试盘上 `config.plist.bak-before-edp-wake-*`。原 NootedGreen bundle 可直接由该回退配置加载。

2026-11-12 15:32 已写入 `/Volumes/OC/EFI/OC` 并读回核验。备份为 `config.plist.bak-before-edp-wake-20261112-153201`，新配置 SHA-256 为 `68196366472a58c387e01e2b574a0c676e256fb6740a7af732e286cba5bb15af`。普通启动、RTC 唤醒画面、物理按键唤醒和硬件 S0ix 驻留均待实机验证。
