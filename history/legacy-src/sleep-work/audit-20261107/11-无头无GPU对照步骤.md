# 无头无 GPU 对照：操作步骤与恢复（2026-11-07）

## 0. 目的

在 macOS 里**完全隐藏 iGPU**（无帧缓冲、无 `.Display_boot`、无 NootedGreen），
用定时睡眠触发 S3，判断 GPU 栈是否是复位的必要条件。

## 1. 已准备的文件（OC 盘 `EFI/OC/`）

```
config-accel.plist      加速配置（回退用）
config-headless.plist   无头配置（NootedGreen off + SSDT-IGPU-OFF + 去 spoof）
ACPI/SSDT-IGPU-OFF.aml  GFX0._STA -> 0（SHA256 b222a034…）
config.plist            当前仍是加速配置
```

`config-headless.plist` 已 `plutil -lint` 通过。

## 2. 切换前

1. 接 AC 电源；
2. 退出 ChatGPT 等持有 idle 休眠断言的应用；
3. 关闭/拔掉不必要的外置 USB（外置介质断言）；
4. 记下当前时间。

## 3. 设置一次性定时睡眠/唤醒（在 macOS 终端）

`pmset schedule` 的日期格式是 `MM/dd/yy HH:mm:ss`。把下面时间改成
“当前时间 + 4 分钟（睡）”和“+7 分钟（醒）”：

```bash
sudo pmset schedule sleep "11/07/26 18:45:00"
sudo pmset schedule wake  "11/07/26 18:48:00"
sudo pmset schedule        # 确认两条都在
```

## 4. 切换到无头配置并重启

```bash
sudo diskutil mount disk2s4
sudo cp /Volumes/OC/EFI/OC/config-headless.plist /Volumes/OC/EFI/OC/config.plist
sudo diskutil unmount /Volumes/OC
```

然后**手动普通重启**。

- OpenCore 选择器仍然可见（用的是固件 GOP），选 macOS；
- macOS 启动后**没有显示输出**，这是预期；
- 等定时睡眠触发。

## 5. 观察什么

| 现象 | 含义 |
|---|---|
| 电源灯熄灭 → 到唤醒时间自动亮起；之后系统仍在运行 | **无 GPU 也能正常 S3** → GPU 栈是必要条件 |
| 电源灯熄灭后几秒/几十秒出现复位/重启灯效 | **无 GPU 仍复位** → GPU 不是必要条件 |
| 一直不睡（灯常亮） | 定时睡眠被阻止或未触发；本轮无效 |

## 6. 恢复（必须做）

1. 强制关机（长按电源）→ 开机；
2. OpenCore 选择器 → `ASUS Sleep Evidence - UEFI Shell`；
3. 输入：

```
map -r
fs0:
cd \EFI\OC
ls
rm config.plist
cp config-accel.plist config.plist
reset
```

（`fs0:` 不对就试 `fs1:`、`fs2:`，用 `ls` 看到 `config-accel.plist` 为准。）

4. 重启后应回到正常加速系统；
5. 清理定时任务：

```bash
sudo pmset schedule cancelall
```

## 7. 回来后采集

```bash
cd /Users/a123456/Documents/ASUS-K3502ZA-睡眠问题
sysctl -n kern.bootsessionuuid
pmset -g log | grep -E "Entering Sleep|Entering DarkWake|Wake from|ShutdownCause|Failure during sleep|powerd process is started" | tail -15
```

如果出现 `Entering Sleep` + 正常 `Wake`（不是 dark wake/复位）→ 无头睡眠成功。
如果只有 `Entering Sleep` + `ShutdownCause`/`Failure 0x1F` → 无头仍复位。

## 8. 风险与边界

- 无显示期间只能靠定时器和电源灯判断；
- 若 macOS 无 GPU 起不来，按第 6 节恢复；
- 本轮不是日常配置，恢复后不保留 `SSDT-IGPU-OFF`；
- 不改 pmset 的其他项，不动加速配置的 kext/ACPI。
