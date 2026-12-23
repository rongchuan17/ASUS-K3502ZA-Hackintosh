# 无加速 GPU 对照方案（详细版，未切换）

- 日期：2026-11-07
- 目标：在**没有 NootedGreen、没有 iGPU spoof** 的配置下，验证系统睡眠是否仍然复位
- 现状：加速配置运行正常；无加速配置已生成但**尚未启用**
- FileVault：Off
- OpenCore 选择器：`ShowPicker=true`、`Timeout=0`（不会自动跳过）
- 恢复入口：OpenCore 自带 `Tools → ASUS Sleep Evidence - UEFI Shell`（已启用）

---

## 1. 配置差异（只有两处）

| 项 | 加速配置（当前） | 无加速配置 |
|---|---|---|
| `Kernel/Add/NootedGreen.kext` | `Enabled = true` | **`Enabled = false`** |
| `DeviceProperties/Add/PciRoot(0x0)/Pci(0x2,0x0)` | `device-id = 499a0000`、`AAPL,ig-platform-id = 0000499a` | **两项都删除** |

其余全部相同：boot-args、ACPI、Lilu/WhateverGreen/AppleALC、USB、SMC 等。

已生成文件（在 OC 盘 `EFI/OC/`）：

```
config-accel.plist   当前加速配置备份，SHA256 e7977c4b…
config-unaccel.plist 无加速配置，     SHA256 801ba03b…
config.plist         仍是加速配置（未切换）
```

无加速配置已通过 `plutil -lint`。

---

## 2. 为什么这样改

- 上游 INSTALL.md 明确：无加速回退要**去掉 `device-id` / `AAPL,ig-platform-id` spoof**；
- 只停用 NootedGreen、保留 9A49 spoof 是**不安全**的：未修补的 TGL 驱动可能匹配并 panic；
- 去掉 spoof 后，TGL 驱动不会匹配 46A6，系统回退到 `IONDRVFramebuffer`（VESA）路径；
- 上游 issue #4 的原始 ASUS EFI（无 spoof、NootedGreen 关闭）**能启动到桌面**，所以这条路径有先例。

---

## 3. 主要风险与对策

| 风险 | 说明 | 对策 |
|---|---|---|
| **黑屏** | 内屏无加速时可能不亮 | ① 先准备 OpenShell 恢复；② 可接 HDMI 外屏；③ 强制重启后进 OpenCore 选择器 |
| **IONDRVFramebuffer 阻止睡眠** | 旧的无加速对照就是被它挡住 | 启动后用 `pmset -g assertions` 检查；若被挡，本轮判为无效对照，不做睡眠 |
| **TGL 驱动误匹配** | 保留 spoof 才会发生 | 已删除 spoof |
| **启动卡住** | 无加速路径本身可能有兼容问题 | 保持 `-v`，看最后一行；用 OpenShell 恢复 config |

---

## 4. 切换步骤（用户执行，需 sudo）

```bash
sudo diskutil mount disk2s4
# 切到无加速
sudo cp /Volumes/OC/EFI/OC/config-unaccel.plist /Volumes/OC/EFI/OC/config.plist
sudo diskutil unmount /Volumes/OC
```

然后**手动普通重启**。

> 切换后如果黑屏：强制关机 → 开机进 OpenCore 选择器 → 运行
> `Tools → ASUS Sleep Evidence - UEFI Shell`，按第 7 节恢复。

---

## 5. 启动后先做资格核对（不要睡眠）

```bash
# 1) 桌面是否可见、能否操作
# 2) 加速器是否真的不在
ioreg -l | grep -i "IOAccelerator" | head
system_profiler SPDisplaysDataType | grep -iE "Metal|Chipset|Resolution"

# 3) 是否有阻睡断言
pmset -g assertions | grep -iE "IONDRV|PreventSystemSleep|PreventUserIdleSystemSleep"

# 4) 记录 boot UUID
sysctl -n kern.bootsessionuuid
```

判读：

- **看不到 `IOAccelerator` / Metal** → 无加速生效；
- `pmset -g assertions` 里出现 **`IONDRVFramebuffer` 的 `PreventSystemSleep`** →
  旧问题的确存在，本轮**不能睡眠**，直接按第 7 节恢复；
- 没有阻睡断言、桌面可用 → 进入第 6 节。

---

## 6. 睡眠测试（需单独同意）

- 点睡眠；
- 若 30–60 秒后自行复位 → 说明**无加速也复位**，GPU 栈不是必要条件；
- 若保持睡眠、按电源键能醒、boot UUID 不变 → **GPU 栈是必要条件**，方向锁定。

醒了以后：

```bash
cd /Users/a123456/Documents/ASUS-K3502ZA-睡眠问题
sysctl -n kern.bootsessionuuid
pmset -g log | grep -E "Entering Sleep|Entering DarkWake|Wake from|ShutdownCause|Failure during sleep" | tail -8
```

---

## 7. 恢复（三种方式，任选）

### 7.1 桌面可用时（最快）

```bash
sudo diskutil mount disk2s4
sudo cp /Volumes/OC/EFI/OC/config-accel.plist /Volumes/OC/EFI/OC/config.plist
sudo diskutil unmount /Volumes/OC
```

然后手动重启。

### 7.2 黑屏时：OpenCore UEFI Shell

1. 强制关机 → 开机；
2. 在 OpenCore 选择器选 `ASUS Sleep Evidence - UEFI Shell`；
3. 依次输入（`fs0:` 可能需要试 `fs1:`、`fs2:`，用 `map -r` 看哪个有 `EFI\OC`）：

```
map -r
fs0:
cd \EFI\OC
ls
rm config.plist
cp config-accel.plist config.plist
reset
```

### 7.3 用 Linux USB（RESCUE1302）

挂载 OC 的 FAT32 分区（卷标 `OC`），把
`EFI/OC/config-accel.plist` 复制为 `EFI/OC/config.plist`，重启。

---

## 8. 判读表

| 无加速启动结果 | 睡眠结果 | 结论 |
|---|---|---|
| 桌面可用、无阻睡断言 | 复位 | **GPU 栈不是必要条件**；问题在平台/固件/其它设备 |
| 桌面可用、无阻睡断言 | 正常睡/醒 | **GPU 栈是必要条件**；下一步查 NootedGreen 的睡眠路径 |
| 桌面可用、但 IONDRV 阻睡 | 未测 | 控制无效；需要先解决 IONDRV 阻睡，或换别的方式 |
| 黑屏 | 未测 | 先恢复；改用 HDMI 外屏或换更保守的显示回退 |

---

## 9. 边界

- 本轮只改 config 的两个点，不同时改 pmset/ACPI/boot-args；
- 无加速配置下不加载 NootedGreen，因此**没有** PTS 标记/CMOS 捕获；
- 睡眠测试仍按“每次单独同意”执行。
