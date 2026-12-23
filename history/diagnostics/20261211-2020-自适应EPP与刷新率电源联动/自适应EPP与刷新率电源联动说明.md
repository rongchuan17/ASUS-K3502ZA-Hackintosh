# ASUS K3502ZA 自适应 EPP 与刷新率电源联动方案（v1.0）

- **工作目录**：`07-增量诊断/20261211-2020-自适应EPP与刷新率电源联动/`
- **设计原则**：纯原生 C/ObjC、零内核/零 EFI 改动、零轮询（`0.00% CPU`）、事件驱动、一键熔断与一键卸载回退。

## 1. 组件架构

| 组件 | 类型与位置 | 监听事件 | 默认策略 |
|---|---|---|---|
| `k3502za-epp-daemon` (`40 KB`, SHA-256 `2720d9f6...`) | Root LaunchDaemon `/Library/LaunchDaemons/org.local.asus.k3502za-epp-daemon.plist` | `IOPSNotification`（插拔电源）+ `NSProcessInfoPowerStateDidChange`（低电量开关）+ `IORegisterForSystemPower`（唤醒，即时 `IOAllowPowerChange` 零睡眠延迟）+ 启动 `+25s/+65s` 复核 | 插电正常 `EPP=48`（`<=102` 保持满血 4.5 GHz 单核睿频）；插电低电量 `128`；电池正常 `128`；电池低电量 `176` |
| `k3502za-refresh-agent` (`41 KB`, SHA-256 `f1b45831...`) | Aqua User LaunchAgent `~/Library/LaunchAgents/local.asus.k3502za-refresh-agent.plist` | `IOPSNotification` + `NSProcessInfoPowerStateDidChange` + `NSWorkspaceDidWakeNotification`（0.5s 防抖） | 插电正常 `120 Hz`；电池或低电量 `60 Hz`；仅匹配当前精确逻辑/物理分辨率且 `usable=1` 的模式，`kCGConfigureForSession` 会话级切换，同电源状态下不覆盖用户在系统设置中的手动修改 |

## 2. 预验收实测
- `-Wall -Wextra -Werror` 零警告通过，`codesign --verify --strict` 通过。
- 内置 2.8K OLED 屏幕（`1440×810 HiDPI / 2880×1620`）实机完成 `120.00 Hz → 60.00 Hz (id=-2147479550) → 120.00 Hz (id=-2147479552)` 往返切换，零残影、`xe-rec-resets = 0`。

## 3. 熔断、自定义与回退
- **临时熔断**：`touch /tmp/k3502za-power-profile-disable`（EPP 立即还原为 `0`，刷新率切换暂停）；删除后自动恢复。
- **仅关闭刷新率切换**：`defaults write local.asus.k3502za.refresh disable -bool true`。
- **自定义 EPP 档位**：写入 `/Library/Preferences/org.local.asus.k3502za-power-profile.plist` 键 `eppAC` / `eppACLowPower` / `eppBattery` / `eppBatteryLowPower`（范围 `0..255`）。
- **一键完整卸载回退**：
  - 卸载用户刷新率代理：`launchctl bootout gui/$(id -u)/local.asus.k3502za-refresh-agent && rm -f ~/Library/LaunchAgents/local.asus.k3502za-refresh-agent.plist`
  - 卸载 Root EPP 守护进程并恢复 `EPP=0`：`sudo ./install_power_profile.sh --uninstall`
