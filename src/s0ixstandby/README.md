# ASUS K3502ZA S0ixStandby v0.5.3 测试 EFI

此包用于 i5‑12500H、Iris Xe `8086:46a6` 的 K3502ZA。原 EFI 配置取自 2026-11-11 的 `config.before-vivobook16x-sleep-20261111.plist`，与工作区 `vivobook16x-sleep-20261111/config.before.plist` 字节一致。引导文件、ACPI 和 kext 取自同一 U 盘的完整 `EFI.zip`。包内保留了机器专用的 SMBIOS 值，请作为本机文件保存。

## 移植差异

- 启用官方 `SSDT-DEEPIDLE.aml` 和 `S0ixStandby.kext` v0.5.3，并加上 `-s0ixdbg` 以便读取 `Recent log`。上游的发布 kext 未签名，由原 EFI 的 OpenCore 注入。
- 停用 `ASUSResetProbe.kext`，清除 `-asusresetprobe`、`-asuswakearmcmos`、`-asuswakearmawake`、`-ngreenwakemark`、`-ngreennvshash`。`-asuswakearmcmos` 会写 CMOS 取证标记，本轮只使用 S0ixStandby 的日志和计数。
- 沿用原 EFI 的 CPUID、SMBIOS、NootedGreen 基线二进制及显示补丁。原有 `_OSI → XOSI` 和 `SSDT-XOSI` 可使 Darwin 下的 `Windows 2015` 查询成立，满足固件 `PEPD._STA` 的枚举条件。Alder Lake 的 iGPU 唤醒复位沿用 v0.5.3 默认关闭设置。
- 打包时省略历史备份和旧 S3 取证脚本，以及 `BOOT` 和 `OC` 下的 `.contentVisibility=Disabled` 文件，方便在其他 OpenCore 选择器里识别独立测试介质。

官方 Release ZIP 与 SSDT 的 SHA-256 均和 GitHub 发布 API 相符。已反编译并核对 SSDT 中的 `\_SB.LPS0`、`\_GPE.LXEN` 和 Darwin 条件，已检查固件转储和原 EFI 的 AML 名称冲突。两份 plist 语法检查通过，启用的 EFI 文件引用齐全，原版 NootedGreen 签名校验通过。原 OpenCore 准确版本未识别，现有 `ocvalidate` 1.0.7 对原配置和测试配置均报出同样的 14 项问题，因此结果仅用于比较差异。实际启动和睡醒待测。[上游发布](https://github.com/labrouss/S0ixStandby/releases/tag/v0.5.3)

## 首次启动

1. 把包内的 `EFI` 文件夹复制到一支独立测试 U 盘的 FAT32 EFI 分区根目录，确认有 `EFI/BOOT/BOOTx64.efi`。保留日用引导介质以便回退。`s0ix-status.sh` 可以解压到桌面后在 macOS 执行。
2. 先用 `pmset -g custom` 记录电源配置。本次读取的接电档 `hibernatemode`、`standby`、`powernap`、`tcpkeepalive` 都为 `0`，`sleep` 为 `1`。如果接电档仍是 `sleep 1`，普通启动检查前可用 `sudo pmset -c sleep 0` 暂停空闲睡眠，检查结束按记录恢复。首启保持开盖。
3. 从固件启动菜单选择测试 U 盘，进桌面先确认内屏亮度、Metal、光标和触控正常。用下列命令核对 Deep Idle 和 S0ixStandby 的匹配结果。

```sh
ioreg -rd1 -c IOPMrootDomain | grep IOPMDeepIdleSupported
ioreg -p IOACPIPlane -w0 | grep -i PEPD
bash ./s0ix-status.sh
```

在脚本所在目录执行最后一行。预期看到 `IOPMDeepIdleSupported` 为真、S0ixStandby 服务存在、Intel `_DSM` 掩码为 `0x7F`（十进制 `127`）以及可用的 LPIT 计数器。先记录上述输出，再安排第一次手动睡眠。

## 首次睡醒与回退

用苹果菜单手动睡眠，按电源键唤醒，检查原会话、内屏画面、亮度和 Metal。重跑 `s0ix-status.sh`，记录 `Last sleep type`、`Last DSM entry/exit`、`Last residency us` 和 C-state 统计。`Last sleep type = 7` 表明走了 Deep Idle，`SLP_S0` 计数有增长才确认本次进入过硬件 S0ix。

回退时通过固件启动菜单选回原 EFI。原配置会在启动时重新设置 `boot-args`。若测试前改过 `pmset`，按之前记录逐个电源档恢复。
