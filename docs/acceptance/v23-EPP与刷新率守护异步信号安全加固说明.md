# EPP 与刷新率守护异步信号安全加固（v1.1，2026-12-11）

## 一、背景（21:06 关机失败复核确认）

- 2026-12-11 `21:06:42` 发起重启后出现一次关机失败，用户确认视觉现象与 `2026-12-09 21:57` 复核一致：**屏幕已变黑（`NootedGreen` `asusWillShutdown` 已熄屏），电源灯/风扇保持运行，需长按电源键强制断电**。
- 取证确认 `21:06:45.73–.85` 全部 GUI 应用和自研代理已正常退出，`21:06:46` `k3502za-epp-daemon` 记录 `exiting cleanly`，`21:06:46.744` `logd` 触碰 `shutdown.0.log` 后彻底停滞，未生成 `shutdown_stall_*.shutdownStall` 与 `.panic`，`launchd.log.1` 未落盘 `Will be calling reboot(2) -> bye`。
- 当时内核运行的仍是旧 `UTBXHCIProbe.kext`（含 3 条常驻 `0x4=USB externaldevice` 断言），`UTBK3502ZAMap.kext` 在 `21:08:34` 重启后才首次加载并清零全部 USB 内核断言。
- 复核源码时发现 `k3502za-epp-daemon v1.0` 与 `k3502za-refresh-agent v1.0` 在 POSIX `signal(SIGTERM)` 回调里直接调用非异步信号安全的 `CFRunLoopStop()`，且 Launchd plist 未显式配置 `EnableTransactions=false`。虽非本次 108s 卡死根因，仍按规范顺手升级至 `v1.1`。

## 二、v1.1 加固内容

1. **异步信号安全退出**：`signal(SIGTERM/SIGINT, SIG_IGN)` + GCD `dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, ...)` 投递到 `dispatch_get_main_queue()` 后设置 `g_shutting_down = YES` 并安全停止主 RunLoop，退出前 `dispatch_source_cancel` + `dispatch_release`。
2. **关机防重入保护**：`g_shutting_down` 保护 `boot+25s`、`boot+65s`、`wake`、防抖刷新回调，避免在关机收尾阶段触发 `sysctl` 或 CoreGraphics 显示模式切换。
3. **电源事件防御性应答**：`k3502za-epp-daemon` 的 `on_system_power_event` 显式对 `kIOMessageCanSystemPowerOff` / `kIOMessageSystemWillPowerOff` 立即执行 `IOAllowPowerChange`。
4. **Launchd 配置加固**：两个 plist 均新增 `<key>EnableTransactions</key><false/>` 与 `<key>ExitTimeOut</key><integer>2</integer>`。

## 三、校验与实测

- `-O2 -Wall -Wextra -Werror` 零警告通过，`plutil -lint` 与 `codesign --verify --strict` 通过。
- Release 与 ASan/UBSan 双构建实测 `SIGTERM` / `SIGINT` 退出码 `0`、零内存/未定义行为告警；Release 版 `SIGTERM` 退出耗时 `1.8–2.8 ms`。
- 制品 SHA-256：
  - `k3502za-epp-daemon`: `84013c9f917e6b9c96cfbbaf24f823c1d17da221fa3c4fa9d73248556c92b5c4`
  - `k3502za-refresh-agent`: `97765dbc07da0b569d732bde4ee5ef43bf422e20bd18880715e24a6f113e59b6`
  - `org.local.asus.k3502za-epp-daemon.plist`: `dbb6dc19513386af1dc9284418792608fc28a016d55642830878afbf89f90e1d`
  - `local.asus.k3502za-refresh-agent.plist`: `742c51849723f47afe2d64cd92839fdd98dcfa9b3c2ba6cfe996b5aa56a0068a`

## 四、一键回退

```bash
# 1. 回退 root 守护与系统二进制
sudo bash "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-2129-EPP与刷新率守护异步信号安全加固/install_v1_1.sh" --rollback

# 2. 回退用户态刷新率 LaunchAgent
cp -p "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-2129-EPP与刷新率守护异步信号安全加固/backups-user-v1_0/local.asus.k3502za-refresh-agent.plist" ~/Library/LaunchAgents/local.asus.k3502za-refresh-agent.plist
launchctl bootout gui/$(id -u)/local.asus.k3502za-refresh-agent 2>/dev/null || true
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.asus.k3502za-refresh-agent.plist
```
