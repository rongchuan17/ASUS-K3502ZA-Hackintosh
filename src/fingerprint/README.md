# K3502ZA FocalTech FT9366 (`2808:a658`) — macOS 原生指纹移植

将 ASUS VivoBook K3502ZA 内置的 **FocalTech FT9366（经 Realtek RTS5811 桥接，USB `2808:a658`）** 完整移植到 macOS（零第三方依赖，无需 Homebrew/libusb/kext/重启）。

核心协议与局部指纹匹配算法改编自开源项目 [`ilyamiro/ft9366-fingerprint`](https://github.com/ilyamiro/ft9366-fingerprint)（LGPL-2.1-or-later），USB 传输层使用 macOS 原生 `IOKit/usb/IOUSBLib.h`，并针对本机实机增加了 `@80b8 → @80b0` 四区 FDT 基线自动校准。

## 能力边界

- ✅ 本机 USB 枚举、采图、本地多指录入与真/假手指识别（已实机验证：真手指 `score=43, ratio=0.76` 通过，异指 `ratio=0.36` 拒识）。
- ✅ 终端 **`sudo` 原生 PAM 指纹验证**（`/usr/local/lib/pam/pam_ft9366.so` → `/etc/pam.d/sudo_local`，不存任何密码，按任意键/超时/SSH/失配无缝回退密码）。
- ✅ 菜单栏 **锁屏自定义指纹解锁助手**（`~/Applications/ASUS指纹解锁.app`，仅在锁屏时唤醒传感器，密码经用户确认后加密存于系统登录钥匙串，通过辅助功能键入解锁）。
- ❌ 不等同于苹果 Secure Enclave 原生 Touch ID（不支持 Apple Pay、系统钥匙串原生生物弹窗、FileVault 预启动解锁）。

## 构建

```bash
cd "/Users/a123456/Documents/k3502z 背光/macos-fingerprint"
python3 build.py
```

## 安装

```bash
cd "/Users/a123456/Documents/k3502z 背光/macos-fingerprint"
sudo ./install.sh --enable-sudo
```

## 常用命令

```bash
ft9366ctl probe                 # 探测传感器与 FDT 自动校准基线
ft9366ctl enroll right-index    # 录入指纹（12 次触摸，权限 0600 存 ~/.local/share/asus-ft9366/fingers/）
ft9366ctl enroll left-index     # 可录入多根手指
ft9366ctl verify                # 验证任意已录入指纹
ft9366ctl list                  # 列出已录入指纹
ft9366ctl delete right-index    # 删除指定指纹
```

## 锁屏解锁配置（可选）

1. 在菜单栏打开 **ASUS 指纹解锁** 图标 → 点击 **「设置锁屏解锁密码（存入钥匙串）…」** 输入当前 macOS 登录密码；
2. 在 **系统设置 → 隐私与安全性 → 辅助功能** 中添加并开启 `/Users/a123456/Applications/ASUS指纹解锁.app`；
3. 按 `⌃⌘Q` 锁屏后，把已录入的手指平贴在指纹传感器上即可自动输入密码解锁（解锁后传感器自动关闭休眠）。

## 卸载

```bash
sudo ./uninstall.sh             # 卸载组件并移除 sudo_local（保留已录指纹模板）
sudo ./uninstall.sh --purge-data # 同时删除本地指纹模板
```


## 2026-11-21 开机登录候选

新增独立的 `prelogin/` 工程，主构建脚本现一并构建 root 凭据服务与「ASUS指纹登录.app」。用户已明确授权将账户密码额外保存到系统钥匙串；本机已安装并完成密码校验、两枚指纹的 root 专用快照和辅助功能授权。首次重启测试因图形会话尚未就绪而无反应，现已补充 1.0.1 启动就绪检查，需再次实测。现有用户锁屏应用继续保留。

开机助手仅在 macOS 的 LoginWindow 图形会话内工作，登录后退出。系统服务只对位于该界面的 root 指纹验证请求返回匹配后的凭据，图形助手只操作已确认账户的安全密码框。未更改 EFI、PAM 或系统登录认证机制；不处理 FileVault 启动前解密，也不提供 Apple 原生 Touch ID 功能。

配置、测试步骤、权限边界、日志及回退方式详见 [prelogin/README.md](prelogin/README.md)。本机部署与独立用户/root 授权读回记录位于 `/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121/`。


### 开机指纹 1.0.2 当前状态

已统一修复登录前 NULL 控制台用户判断，开机助手改为直接运行后台循环，避免 AppKit 启动依赖。新版专用系统钥匙串条目为 `org.local.asus.ft9366-prelogin.v2`，原 v1 加密条目保留供回退。新版程序重新添加辅助功能权限后，独立 root 检查已确认 `accessibility=yes`、`readable=yes`，两枚保护模板有效。编译、签名、真实空用户状态与拒绝场景测试通过。实际退出登录后的指纹登录仍待确认；保存工作退出登录即可测试，无需为了本次用户态更新再次重启。完整说明和回退方法见 `prelogin/README.md`。


### 1.0.3-direct-entry 启动配置修正

最新登录前日志确认，中间 launcher 改变了 TCC 的 responsible 身份，使已授权应用在正式启动链中仍被拒绝。现在 LaunchAgent 直接启动应用的 --prelogin 模式；1.0.2 程序二进制、钥匙串及已有授权均保留。正式初始程序与参数的 root 检查和加密凭据可读性已通过，实际 LoginWindow 指纹登录尚待退出登录后验证。详见 prelogin/README.md。


### 1.0.4-ui-host：修正匹配后的界面定位

真实登录前测试已经确认指纹匹配与凭据送达成功，随后因只遍历 loginwindow 的 AXChildren 而未找到密码框。新界面客户端支持实际焦点、AXWindows 和系统认证宿主；宿主须满足限定路径/UID及 Apple 签名，仍须确认目标账户、唯一可写安全密码框和焦点才提交。原凭据服务及加密条目保留，当前 root 辅助功能和凭据可读检查通过。实际登录界面提交待下一轮退出登录验证；详细现场、测试范围与回退见 prelogin/README.md。


## 2026-11-21 指纹开机登录详细交接

当前安装仍为 1.0.4-ui-host，真实自动登录测试依然失败。指纹匹配及凭据交付已证实；SecurityAgent可遍历15个节点，但全局焦点查询返回-25204，最终未提交密码。还不能确定首先拒绝的控件识别条件。后续焦点修正尚未写入、编译或部署。

用户要求详细记录并交接给下一位AI，本次只更新记录，没有继续试改或停用当前方案。完整材料在本工程的 `prelogin/HANDOFF-20261121.md` 和 `prelogin/HANDOFF-PROMPT-20261121.txt`，也可打开工作项目中的权威交接：

- [详细交接记录](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/reference/FT9366指纹登录-详细交接记录-20261121.md)
- [完整接手提示词](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/reference/FT9366指纹登录-接手AI提示词-20261121.txt)
- [只读现场目录](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121/handoff-20261121)
