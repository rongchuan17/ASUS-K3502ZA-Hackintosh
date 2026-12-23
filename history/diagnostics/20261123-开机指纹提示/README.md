# ASUS K3502ZA 开机指纹提示

独立 LaunchAgent 在开机或注销后的 macOS 登录界面显示圆角磨砂提示。采集到指纹后显示「正在识别指纹」，随后按 FT9366 的实际匹配结果显示「指纹识别成功」或「指纹识别失败」。失败时提示松开手指后重试。提示约 2.2 秒自动消失，鼠标可穿过提示窗，焦点留在原登录控件。

## 安装与验收

2026 年 11 月 23 日已在本机安装 1.0.0，安装后的应用签名、文件归属和 LaunchAgent 与构建产物核对通过。19:42 重启后，用户确认登录正常并看到提示框。提示组件日志于 19:42:45 更新，原登录服务和助手日志于 19:42:46 更新。

1. 打开 `build/ASUS开机指纹提示.pkg` 并完成 macOS 管理员授权。
2. 保存工作后退出登录。到达 macOS 登录界面后，选择平时使用的账户。
3. 先触摸未录入的手指，观察失败提示。松开后等待下次采集，再用已录入的手指触摸，观察成功提示和桌面是否正常进入。
4. 接着验证手动密码登录。如果要覆盖冷启动，再重复一次重启后的触摸测试。

## 构建与诊断

在本目录运行 `python3 build.py`。构建包含 x86_64 编译、严格应用签名验证、日志解析自测、LaunchAgent 配置检查和本机安装包生成。桌面可用应用可执行文件的 `--preview scanning|success|failure` 模式查看各状态。

提示组件从 `/var/log/asus-ft9366-prelogin-service.log` 文件末尾跟读组合事件。首次信息来自服务成功采集后的 `touch wait result=0`。采集完成时才有这条记录，因此反馈延迟包含传感器采集时间。只有同一轮的 `captured touch; matched=yes/no` 才驱动成功或失败提示。成功后若系统快速切换到桌面，提示随登录界面消失。

提示组件自己的状态记录在 `/var/log/asus-ft9366-hud.log`。入口准备就绪时记录 `fingerprint HUD ready in LoginWindow`。弹窗调用后记录 `touch`、`match` 或 `nonmatch` 及窗口可见状态。

登录前窗口由 AppKit 的 `canBecomeVisibleWithoutLogin` 和独立的 LoginWindow LaunchAgent 提供。 [Apple 登录窗口示例](https://developer.apple.com/library/archive/samplecode/PreLoginAgents/Listings/PreLoginAgentCocoa_AppDelegate_m.html)

## 日常锁屏助手

`python3 build_lockscreen.py` 从已归档的锁屏助手源码构建 1.0.2。它直接在原采集及匹配结果处发出提示。窗口使用仅容纳提示窗的 SkyLight 空间，以适应 Tahoe 把锁屏界面放在独立空间的行为。2026 年 11 月 23 日用户确认锁屏上的试验窗可见。该显示方式依赖未公开的图形接口，系统升级后需复测。 [相关实现记录](https://github.com/aNasiusA/nocta/blob/main/docs/LOCK_SCREEN.md)

`python3 deploy_lockscreen.py install` 在登录桌面后运行，原应用备份到本目录 `rollback`。1.0.2 已部署。若需恢复原助手，运行 `python3 deploy_lockscreen.py rollback`。

2026 年 11 月 23 日 19:39，实际锁屏出现一次未匹配提示和两次匹配成功提示，两次正确指纹均退出锁屏。用户确认「功能正常」。

打开系统设置中的「隐私与安全性 → 辅助功能」，给 `~/Applications/ASUS指纹解锁.app` 授权。在锁屏后先用未录入手指、再用已录入手指验收。实时指纹匹配状态由该应用记录在子系统 `org.local.asus.ft9366-unlock` 中。 [Apple 辅助功能授权说明](https://support.apple.com/guide/mac-help/allow-accessibility-apps-to-access-your-mac-mh43185/mac)

换版后可以在桌面以应用自己的图形身份运行 `--hud-authorize-keychain`，按系统提示对现有锁屏密码项目选择「始终允许」。该入口只报告无弹窗读取的结果。锁屏采集中禁止钥匙串交互，读取完成后再次检查锁屏状态才送出密码。 [Apple 钥匙串授权说明](https://support.apple.com/guide/keychain-access/kyca1243/mac)

## 卸载

登录桌面后在本目录运行 `sudo /bin/sh ./卸载.sh`。卸载对象是提示应用、它自己的 LaunchAgent 和安装收据。
