# ASUS K3502ZA 风扇驱动 v1.0.8

v1.0.8 已安装到外置 `/Volumes/OC`，签名和二进制回读通过。安装后当前会话仍在运行 v1.0.7。新版本的实机验证需要从外置 OC 重启。

v1.0.7 实机收到 Full blast 后进入手动初始化，随后触发温度或测速保护并恢复自动控制。48 组配对样本中，EC 温度为 80–93°C，实际转速为 4112–4136 RPM，两组自动控制字节均已恢复为 156。旧版共用一个退出状态，无法确定保护触发的瞬时读数。见 [实机采样](fan-v1.0.7-readback.txt)。

v1.0.8 保留 85°C 的手动占空比保护线。目标为最高档且 EC 温度达到 85°C 时，驱动先恢复自动控制，再启用华硕原厂性能档。该次最高档请求持续期间由原厂曲线决定实际转速。切回 Auto、更换目标或进入睡眠时恢复进入前的档位。如果温度仍在保护线以上，其他固定转速请求会退出并恢复自动。驱动分别记录温度读取失败、达到保护温度、降速后升温和测速无效。

23 项原厂策略及故障注入、14 项测速及编码、36 项手动策略离线测试通过。重启后用 `ManualFanResult`、`ManualFanTemperatureC`、`ManualFanMeasuredRPM` 和 `ManualFanFactoryProfile` 验证响应。进入原厂性能档时，`ManualFanResult` 应显示 `factory-full-blast-thermal`，切回 Auto 后确认档位恢复。

## v1.0.7 记录

v1.0.7 已安装到外置 `/Volumes/OC`，签名和回读通过。v1.0.6 以 6798 RPM 为目标时仍发生一次输出覆盖，占空比从 240 读回 111。故障锁阻止了重新接管，之后 12 次固件采样都确认自动控制已恢复，实际约 4050–4066 RPM。见 [v1.0.6 实机采样](rpm-oscillation-v1.0.6.txt)。

本机 DSDT 的 `SF_A` 在写手动输出前会清除 EC `0x0523` 与 `0x0524` 两个字节的 bit 7。EC 的 `0x9DD7–0x9DF6` 例程在任一位开启时仍会写原厂 PWM。旧版只处理了 `0x0523`，留下了第二个自动写入分支。新版按原厂次序确认两个控制位均关闭，再开始调速。Auto、失败或电源切换时按原值恢复两个控制位。第二个控制位的实际初值、以及修复后的转速稳定性仍需重启验证。

v1.0.7 通过 21 项原厂策略、14 项测速及编码、28 项手动策略离线测试。实机可用 `sudo ./build/asusfan control-readback` 同时确认 `AutomaticControl` 和 `AutomaticControlSecondary`。在之前的固定目标下采样至少 60 秒，再切回 Auto 核对恢复。

## v1.0.6 记录

v1.0.6 已安装到外置 `/Volumes/OC`，签名和文件回读通过。v1.0.5 实机保持目标 6798 RPM 时，实际转速在约 3550–6734 RPM 间波动。采样中驱动逐步提高占空比，达到 254 时回读降至 92，驱动恢复原厂控制，数秒后应用又发起手动控制。固件独立回读确认自动控制字节在 28（手动）和 156（自动）之间切换。见 [实机采样](rpm-oscillation-v1.0.5.txt)。

新版将手动占空比上限降至 240（原始单位），以 1.8 秒间隔更新，每次最多改变 4 个单位，并对测速做低通滤波，目标 ±150 RPM 内保持当前占空比。若发生读回错误或触发温控保护，驱动恢复原厂自动控制，并拒绝新的手动请求，直到收到 Auto 或管理员执行 `sudo ./build/asusfan restore`。接近标称最高转速的目标可能受新占空比上限限制。21 项原厂策略、14 项测速及编码、22 项手动策略离线测试通过，实机验证待重启。

重启后用之前出现波动的同一个固定目标复测至少 60 秒。观察 `ManualFanResult`、`ManualFanDuty`、`ManualFanMeasuredRPM` 和 `ManualFanFilteredRPM`，再切回 Auto 并用 `control-readback` 核对自动控制位。若驱动显示 `manual-upper-limit`，说明它在上限处保持输出。

## 早期版本记录

v1.0.5 已安装到外置 `/Volumes/OC`，签名和文件回读通过。v1.0.4 实机收到 Macs Fan Control 请求后报 `manual-entry-unconfirmed`。同次开机回读得到 `0x0520=0x80`、`0x0521=0x8C`、`0x0523=0x9C`、`0x9030=0x00`、占空比 114 和 4136 RPM。固件 `0xBD2C` 的 `JNB ACC.7, 0xBD32` 在输出状态位 7 清零时进入允许分支，v1.0.4 把这个条件写反了。新版用实机样本验证了判断，并对固件状态、策略写入、占空比写入与回读分别报告结果。

可写的 `F0Tg`、`F0Md` 和 `FS! ` 分别接收目标转速和两种 SMC 手动模式请求。实际、最小和最大 RPM 已实机验证。

重启并打开 Macs Fan Control 后，先在 **Custom** 选一个高于当前转速约 1000 RPM 的目标，例如当前约 3000 RPM 时选 4000 RPM。观察 15–30 秒，随后点 **Auto**。在本目录用 `./build/smcfan` 检查目标键与实时转速，用 `ioreg -r -l -c AsusK35FanControl -d 1` 检查 `ManualFanResult`、`ManualFanDuty` 和测速数据。切回 Auto 后，`sudo ./build/asusfan control-readback` 应显示自动控制字节的最高位重新置位，例如原值 156（`0x9C`）。也可用 `sudo ./build/asusfan restore` 请求立即恢复。新版加载、硬件写入、目标收敛和 Auto 恢复待实机验证。

驱动在工作线程执行 ACPI 写入，用实时 RPM 调整风扇输出，写后核对固件读回。温度达到 85°C、降速期间比接管时上升 5°C、测速无效或固件读回失败时恢复自动控制。降速幅度限制在初始自动占空比以下 20 个原始单位，故部分较低目标可能达不到。进入睡眠时释放手动控制。离线测试通过 21 项原厂策略及故障注入、14 项测速及编码、16 项手动调速策略检查。新增链接符号均在本机内核导出。

v1.0.2 已在实机验证。VirtualSMC 注册成功，`FNum = 1`，`F0Ac = 4136 RPM`，与 Macs Fan Control 1.5.23 截图一致。AppleSMC 读取 `F0Mn` 和 `F0Mx` 均返回 132（键缺失），应用因此显示 `65535 — 4136 — 65535`。

外置 OpenCore 分区 UUID 为 `44850DE5-5A93-43B2-AAC9-C455AF6047E4`。v1.0.5 替换风扇 kext 的 `Info.plist` 和 Mach-O，安装时核对的 `config.plist` SHA-256 为 `adee037e2c592193bef0f64413edf0d8580a1988137e194fbfe83fd12f35cb7c`。

## 重启后验证

从上述外置 OpenCore 启动，然后在本目录运行。

```sh
./build/asusfan snapshot
ioreg -r -l -c AsusK35FanControl -d 1
./build/smcfan
sudo ./build/asusfan watch 12
sudo ./build/asusfan control-readback
```

- `Build` 应显示 `k35fan-v1.0.8-smc-control`，`FanSMCSubmissionResult` 应为 `0`。
- `smcfan` 检查 `FNum = 1`、实时转速 `F0Ac` 以及范围 `F0Mn = 2198` 和 `F0Mx = 6798`。按本机此前的 `RawProfileStatus = 0x00030000` 预期为这组值。两次取样之间的实际速度变化可能导致 `F0Ac` 和 `CPUFanRPM` 略有差异。
- 重新打开 Macs Fan Control 1.5.23，确认列表中有一个风扇且实时转速随风扇变化。原厂性能档可继续通过 `sudo ./build/asusfan boost 30` 启用，驱动自动恢复原档。

## 原厂标称范围和手动调速排查

DSDT 的 `FANL` 把原厂风扇 0 的目标计数写到 EC `0x9340–0x9359`。两套硬件配置的最低运行目标都是 980 计数，性能档最高目标分别为 317 或 392 计数。`GQFS` 的 `0x00100000` 状态位反映 `FANL` 读取的同一个硬件选择信号。驱动用它选择最高目标，换算为最低运行目标 2198 RPM、最高目标 6798 或 5497 RPM。标称值来自原厂曲线，实际转速会随温度、停转策略和风扇公差变化。

固件 ACPI `K0_E` 提供 `RF_O` 和 `WF_O`。EC 的命令表把 `0x83`、`0x84` 分派到 `0xEA45`、`0xEA57`，二者经 `0xBCD9` 处理风扇输出。实机只读样本中，`RF_O(0)` 返回 74，自动控制字节为 156，`F0TS=719` 与固件内部转速均换算为 2997 RPM。`control-readback` 在 v1.0.4 也读取固件的输出控制开关 `0x9030`。

## 测速依据

本机 DSDT 的 `ECW1` 基址是 `0xFE0D0380`，`F0TS` 在偏移 `0x68`。随 K3502ZA BIOS 312 提取的 IT5571 固件在文件偏移 `0xA860` 的例程读取硬件测速计数。它在 `0xA8DF` 将计数按小端写到 EC XRAM 的 `0x03E8 + 2 × 风扇索引`，在 `0xA8EC` 装载 `0x20E1F8` 并调用整数除法，随后把商写到 `0x9056 + 2 × 风扇索引`。计数为零或达到 `0x3FFF` 时，固件把两处字段都清零。详细指令见 [EC 反汇编](ec-tachometer-disassembly.txt)。

因此用 `2,155,000 ÷ F0TS` 取整数 RPM。旧的 AML 方法 `FS_C` 先对计数取反，历史采样的大部分值经旧公式都会变成 `14`。在 23 份同机 macOS 和 Linux 存档里，新公式回放得到 308–4452 RPM，其中一份为 Linux 睡后采样，其余为 2391–4452 RPM。23 份快照的 `F1TS` 均为零，候选只发布第一个风扇通道。

驱动匹配原始 DSDT 指纹后，只读映射两个测速字节。VirtualSMC 的读键回调直接读取已建立的映射。原策略 21 项测试和测速、标称范围及 SMC 编码 14 项测试通过。v1.0.3 与已加载验证的 v1.0.2 使用同一套外部链接符号。构建使用公开的 [VirtualSMC 1.3.8 SDK](https://github.com/acidanthera/VirtualSMC/tree/1.3.8/VirtualSMCSDK)。

## 回退

从可用系统进入后，在本目录运行 `python3 deploy.py rollback`，随后正常重启。这会恢复已实机验证的 v1.0.3，备份在 `rollback-v1.0.3/AsusK35FanControl.kext`。
