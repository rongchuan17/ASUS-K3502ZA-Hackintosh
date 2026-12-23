# K3502ZA 键盘背光 — macOS 移植（F6 点按开关 + 长按循环调亮）

把 Windows 下已验证的 ASUS WMI 键盘背光通路移植到本机 K3502ZA 黑苹果（macOS Tahoe 26.7.1，OpenCore）：

```text
DEVS(Device_ID=0x00050021, Control_status=0x80|level)   level: 0=关 1=低 2=中 3=高
DSTS(Device_ID=0x00050021)                              读回状态，level = raw & 0x7F
```

## 1. 按键规格（作用于 F6，兼容 F7）

由于本机 BIOS/EC 认为原机无背光，**F7 被固件彻底吞掉**（PS2 与 ATK 均无事件）；因此使用相邻的 **F6**（`kVK_F6 = 97`）：

| 操作 | 行为 |
| --- | --- |
| 点按 F6（≤ 450ms） | 背光关 → 开（恢复上次档位，默认中亮 2）；开 → 关（0） |
| 背光开着时长按 F6（> 450ms） | 低(1) → 中(2) → 高(3) → 低(1) 循环步进（每 400ms 一档），松手保持并保存 |
| 背光关着时长按 F6（> 450ms） | 先以低亮(1)点亮，继续按住则 1 → 2 → 3 → 1 循环 |
| 带修饰键（Shift/Ctrl/Opt/Cmd + F6） | 原样放行给应用，不拦截 |

## 2. 架构（结合 Tahoe TCC 与 root 权限实测结论）

```text
F6（原始键码 97，不经 hidutil 映射；F1–F5 保持原 f1-mute 映射不动）
    │
    ▼
~/Applications/ASUS键盘背光.app（菜单栏常驻，LSUIElement=true，用户 LaunchAgent 自启）
    │  AXIsProcessTrusted() 显式校验辅助功能权限
    │  Active CGEventTap 只拦截无修饰键的 F6/F7 并返回 NULL（终端不会漏出 ^[[17~）
    │  状态机：点按开关 / 长按步进，异步串行发命令（绝不阻塞事件流）
    │
    ▼  Unix Domain Socket (/var/run/k3502za-backlight.sock, 0660 root:admin)
/usr/local/bin/kbl_helper（真正的 root LaunchDaemon: /Library/LaunchDaemons/）
    │  uid=0 调用 IORegistryEntrySetCFProperties + 睡眠唤醒后自动恢复背光档位
    │
    ▼
K3502ZABacklight.kext（挂在 PNP0C14/_UID=ATK，OpenCore 注入，不碰 kmutil）
    │  WMNB 20 字节调用（与本机 AsusK35FanControl 同形，DSDT 指纹 fail-closed）
    ▼
DEVS / DSTS → EC → 键盘背光 LED
```

## 3. 构建与离线自测

```sh
cd "/Users/a123456/Documents/k3502z 背光/macos-backlight"
python3 build.py                  # 全量构建（kext + 用户态 + 自测）
python3 build.py --userspace-only # 仅构建用户态（kbl_helper / ASUS键盘背光.app / kblctl）
```

## 4. 安装

1. **安装用户态组件（清理坏的 F6/F7 hidutil 映射、装 root `kbl_helper`、装 `ASUS键盘背光.app` 与登录自启；不改动 EFI）**：
   ```sh
   cd "/Users/a123456/Documents/k3502z 背光/macos-backlight"
   sudo ./install.sh
   ```
2. **一次性授予「辅助功能」权限**：
   - `ASUS键盘背光.app` 首次启动会自动弹窗提示；在 **系统设置 → 隐私与安全性 → 辅助功能** 中添加并开启 `~/Applications/ASUS键盘背光.app`。
   - 开启后会自动生效（菜单栏图标不再带 `!`，状态显示「F6 拦截运行中」）。
3. **如需将 `K3502ZABacklight.kext` 安装到当前实际引导的 OpenCore EFI**（先手动挂载目标 EFI，确认它是可写 FAT 分区且与当前 `boot-args` 一致）：
   ```sh
   sudo ./install.sh --install-efi /Volumes/你的OC挂载名
   ```

## 5. 验证与排查

```sh
# 查状态 / 调亮度（装好 kbl_helper 后无需 sudo）
kblctl status
kblctl level 3
kblctl level 1
kblctl level 0

# 确认 F1-F5 映射干净（只剩 5 条）
hidutil property --get UserKeyMapping

# 查看日志
/usr/bin/log show --last 2m --info --predicate 'subsystem == "org.local.asus.k3502za-backlight"'
```

## 6. 卸载

```sh
sudo ./uninstall.sh
# 若同时要从指定 EFI 移除 kext：
sudo ./uninstall.sh --remove-efi /Volumes/你的OC挂载名
```
