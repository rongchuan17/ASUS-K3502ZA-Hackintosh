# FT9366 开机登录助手（2026-11-21）

在 macOS 已启动、尚未登录账户的 LoginWindow 界面，使用现有 FT9366 录入指纹触发普通账户密码登录。原有「ASUS指纹解锁」用户登录项继续处理登录后的锁屏。

## 部署状态

当前安装为 1.0.6-ui-confirm。实际退出登录后，未录入手指匹配失败，右手食指匹配成功。密码框写入和 `AXConfirm` 均返回 `0`，用户确认进入桌面。随后实际验证了正常密码登录，以及用户恢复辅助功能授权后的原「ASUS指纹解锁」锁屏解锁。 [实测记录](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121/login-ui-confirm-20261121.log) · [部署回执](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121/deployment.json)

一次重启后的首次登录捕获到右手食指触摸，但匹配失败，流程停在指纹匹配阶段。随后用同一版本重启复测，用户确认指纹可以登录。首次失败的根因和复测所需触摸次数尚未确认。 [首次重启日志](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121/login-ui-reboot-20261121.log)

1.0.5 的只读实测定位到首个拒绝条件 `login_action_unrecognized`。SecurityAgent 的 `login` 窗口里，识别到 `FocusedUser` 目标账号和可写的 `UserPasswordTextField`。此安全字段以 `AXConfirm` 提交，并且有同一 PID 的应用内焦点。旧版依赖登录按钮的文本识别和全局焦点，两项在该窗口均不可用。 [只读实测记录](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121/login-ui-diagnostics-20261121.log)

历史交接和 1.0.4 现场仍存于 `handoff-20261121/` 及交接文档。 [FT9366 指纹登录详细交接](/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/reference/FT9366指纹登录-详细交接记录-20261121.md)

当前 FileVault 为关闭状态。本实现工作在 macOS 的登录界面，不处理 FileVault 的系统启动前解密，也不提供 Apple 原生 Touch ID、Apple Pay 或 Secure Enclave 功能。

## 组件

- `/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service`：root 服务，显式访问 `/Library/Keychains/System.keychain` 的单一 generic-password 条目，当前服务名 `org.local.asus.ft9366-prelogin.v2`、账户 `a123456`。钥匙串默认访问控制信任条目创建程序；后台服务禁止交互式钥匙串授权。
- `/Library/LaunchDaemons/org.local.asus.ft9366-prelogin-service.plist`：系统启动时运行凭据服务。
- `/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app`：配置窗口和 LoginWindow 图形会话助手。
- `/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist`：`LimitLoadToSessionType=LoginWindow`，登录界面启动，账户登录后退出。
- `/Library/Application Support/ASUSFingerprintLogin/config.plist`：固定目标账户的非敏感配置，root:wheel 0644。
- `/Library/Application Support/ASUSFingerprintLogin/fingers`：root:wheel 0700，模板文件 0600，仅 root 凭据服务读取。不会在用户修改录入后自动同步；再次配置并验证账户密码才更新副本。
- `/var/run/org.local.asus.ft9366-prelogin.sock`：目标账户所有、0600；服务器检查对端 UID，客户端检查服务器 UID 为 root。

配置请求仅接受当前控制台内已登录的目标账户，并先验证该账户密码。模板快照校验所有者、权限、文件类型及格式。验证请求仅接受 root 且控制台确实位于 loginwindow；指纹匹配成功后，再次核对登录状态才返回密码。用户登录或图形助手断开连接会取消采集并释放 USB。服务在用户会话内保持空闲，继续让原锁屏程序和 sudo 使用传感器。

图形助手核对 Apple 签名、系统路径和 UID，并验证处于前台的 SecurityAgent 窗口、选定账户及应用内焦点。写入前和确认前分别验证同一个安全密码框，通过该字段公开的 `AXConfirm` 请求系统进行密码认证。账户、窗口或焦点无法确认时停止本次尝试。密码仅用于安全字段，原始缓冲区使用后擦除。Cocoa 和 Security 框架仍可能有短暂的内存副本。 [Apple AXConfirm 文档](https://developer.apple.com/documentation/applicationservices/kaxconfirmaction)

## 使用与验证

1. 在 root 权限检查已确认 `accessibility=yes`、`readable=yes` 后，保存工作并退出登录，停在 macOS 登录界面；本次纯用户态更新无需重启。
2. 若显示账户列表，首次测试先点选 `123456` 账户，再用已录入的食指触摸并松开。
3. 观察能否直接进入桌面；不成功时可以照常输入账户密码登录，保留本次日志再排查。

当前账户的普通命令行宿主可能导致 TCC 将辅助功能权限归因到终端或 Codex；因此直接执行 `--check` 出现 `accessibility=no` 并不代表应用未获授权。本次已通过独立 launchd 任务分别验证 UID 501 和 UID 0 的真实应用身份均有授权，检查任务随后移除。

日志：`/var/log/asus-ft9366-prelogin-service.log`、`/var/log/asus-ft9366-prelogin-agent.log`，root 所有、0600，只记录服务、匹配、权限及提交结果，不记录密码、模板或图像。

## 构建、配置和回退

在此目录执行 `python3 build.py --client` 可单独构建登录客户端。`--client-diagnostics` 构建只读测量版。完整构建 `python3 build.py` 需要 Xcode Command Line Tools，并同时构建服务等本地目标。首次安装脚本 `install.py` 遇到已有组件时退出。已安装应用双击后进入原生配置流程，优先通过钥匙串正常授权读取原锁屏条目，无法读取时使用安全输入框。

如需移除此方案，用管理员权限执行此目录的 `rollback.py`。它只停止新增服务、移除新增组件及系统钥匙串内对应的单个条目，保留原用户锁屏程序、用户钥匙串密码、指纹录入和正常密码登录。

本次验证通过：编译（含 `-Werror`）、代码签名、通信帧与超长/截断拒绝、原始缓冲区擦除、正常模板读取、可写文件/目录拒绝、文件/目录符号链接拒绝、截断模板拒绝、真实服务的已登录用户请求凭据拒绝、异常报文后服务存活及用户/root 辅助功能权限。签名和安装文件哈希见 `deployment.json`。

参考：[Apple DTS：LoginWindow LaunchAgent 的 root 图形会话](https://developer.apple.com/forums/thread/696859)、[Apple：Daemons and Agents](https://developer.apple.com/library/archive/technotes/tn2083/_index.html)、[Apple：登录钥匙串](https://support.apple.com/en-euro/guide/keychain-access/kyca2429/mac)。


## 1.0.1：首次重启无反应的启动修正

2026-11-21 15:53 启动的助手 PID 277 确实存在，后台项目也为 enabled/allowed；但专用 agent 日志为空，凭据服务没有匹配记录。限定时间的进程日志显示：助手在 15:53:03 进入 AppKit 初始化时无法查找 WindowServer 服务，随后反复报告无效的图形连接，直到 15:54:21 手动登录时由系统结束。由此判断首次失败发生在进入指纹循环以前，不能归因于指纹不匹配或密码错误。

新增 `src/prelogin_launcher.c`，安装到 `/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher`。LaunchAgent 先运行该启动器；它仅在控制台为 root 的 loginwindow 且 `CGSessionCopyCurrentDictionary` 返回有效会话后，使用 exec 运行原图形助手。这使助手不会继承启动器早期尝试图形连接时的进程内状态。等待中每五秒记录一次控制台与 Security session 元数据；超过 120 次一秒轮询则非零退出，由 launchd 的原有重试策略接续。用户已经登录时立即正常退出，不访问指纹、钥匙串或图形接口。

该等待方法参考 [Apple PreLoginAgents 的就绪等待示例](https://developer.apple.com/library/archive/samplecode/PreLoginAgents/Listings/PreLoginAgentCocoa_main_m.html)。本次仅安装启动器和更新原 LaunchAgent 的 ProgramArguments，原已授权应用与凭据服务的二进制哈希未变，系统钥匙串、指纹副本和现有用户锁屏助手均保留。`update-launcher.py` 保留旧启动配置与诊断日志后执行增量部署。

启动状态测试已通过：未知会话等待、图形未就绪等待、就绪后启动、非 loginwindow 的 root 会话等待、已登录用户退出、超时重试。真实 root 启动器退出和既有辅助功能授权的独立检查结果见 `fix-check-*.txt` 与 `deployment.json`。下一轮需要重启或退出登录后再次验证实际指纹登录，不能把启动器状态测试当作指纹登录成功。


## 1.0.2：统一空控制台用户判断及新版凭据访问

第二轮日志显示 Security session 属性 `0x30` 已包含图形访问权限，但 `SCDynamicStoreCopyConsoleUser` 始终返回 NULL、UID 为 -1。SDK 头文件明确说明 NULL 既可能表示尚无人登录，也可能表示错误；1.0.1 只接受用户名 loginwindow 的判断不成立。

`login_state.c/.h` 现为启动器、图形助手及凭据服务提供统一规则：NULL 用户只能在 `/dev/console` 属于 root 且存在实际 UID 0 的系统 loginwindow 进程时通过。显式 loginwindow/UID 0 也接受，普通用户、真正的 root 登录、控制台读取失败、没有 root loginwindow 或状态矛盾均拒绝。启动器另外要求 `SessionGetInfo` 的图形访问位和有效 CGSession。回归测试覆盖了本机日志中真实出现的 NULL/UID -1 状态，以及上述拒绝情形。

开机助手在 `--prelogin` 模式直接启动 dispatch 循环，使用 libproc 找到系统 root loginwindow，避免在登录前依赖 NSApplication 的启动回调及 Launch Services 的应用列表。配置与授权窗口仍使用 Cocoa。服务新增采集请求、设备打开、触摸结果、是否匹配、钥匙串错误码等阶段日志；不记录密码、模板或图像。验证请求还检查 root 客户端进程路径确为安装的专用助手。状态接口只返回凭据可读性和错误码，读取缓冲区在服务内擦除，不将密码返回到状态客户端。

更新后旧条目的访问控制拒绝新版服务，读取报 -25293，原生配置更新 ACL 报 -25308。因此新建创建程序专用的 `org.local.asus.ft9366-prelogin.v2` 加密条目；账户密码经 OpenDirectory 再次验证后保存，已确认新版服务实际可读。旧 v1 加密条目保留在系统钥匙串供回退，当前服务不会读取。回退脚本覆盖移除这两个明确命名的条目，不导出密码。

本机使用临时代码签名，更新的程序不能沿用旧二进制的授权身份。用户明确允许临时关闭并重新开启此应用的辅助功能权限；仅开关切换后 root 检查仍失败，继续使用 Apple 的按应用重置方法刷新同一应用的权限，不更改其他应用的授权。参考 [Apple：按应用重置受保护资源权限](https://developer.apple.com/documentation/xcode/resetting-access-to-protected-resources-in-macos)、[Apple DTS：临时代码签名身份与 TCC](https://developer.apple.com/forums/thread/751658)。最终实测状态与独立 root 检查记录保存在部署回执中。


最终部署前读回：root 启动器和不初始化 AppKit 的 worker 均在已有用户会话下正常退出；独立 root 状态任务为 `accessibility=yes uid=0 daemon=yes account=a123456 credential=yes protected_fingers=2 loginwindow=no readable=yes keychain_status=0`。临时检查任务已移除。系统辅助功能授权最初的自动审批拒绝在用户明确同意临时关闭/开启后解决；未修改 TCC 数据库，也未重置其他应用权限。实际退出登录后的触指登录仍待用户确认。


## 1.0.3-direct-entry：修复实际启动链的 TCC 归因

用户又一次报告失败。本次 17:08:26 的 TCC 日志明确记录：accessing/requesting 为 `org.local.asus.ft9366-prelogin.app`，responsible 则为 `org.local.asus.ft9366-prelogin.launcher`，`AUTHREQ_SUBJECT` 为 `/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher`。实际助手因此一直报告 `accessibility=no`，还未请求采集。先前直接启动应用做 root 检查得到的 `yes`，并未覆盖正式配置中先启动 launcher 再 exec 的路径，这是前次验证范围的遗漏。

1.0.2 的助手已经不初始化 AppKit，因此无需再由独立启动器延迟图形程序初始化。现只将原 LaunchAgent 的 `ProgramArguments` 改为安装应用的可执行文件及 `--prelogin`，由 launchd 直接启动已授权映像。原 launcher 文件保留供历史诊断与回退，不再位于正式启动链中。应用、凭据服务、钥匙串、指纹副本和授权记录均未更改；1.0.2 的版本字符串仍会出现在助手日志中，这是预期的二进制未重编译状态。

`update-direct-entry.py` 保存旧配置和本轮日志后进行增量部署。`verify-direct-entry.py` 从正式配置读取原样的初始可执行文件和参数，在当前已有用户会话下执行 root 启动检查，确认 `accessibility=yes` 且 worker 按设计正常退出；另确认凭据可读和模板数量。比较检查只发现 ProgramArguments 这一项变化，所有安装的程序哈希不变。检查仍不能替代实际 LoginWindow 会话测试；下一轮保存工作并退出登录即可，无需为纯配置变更重启。现场见 `v102-prelogin-tcc.log`，读回见 `direct-check-*.txt`，实际结果见部署回执。


## 1.0.4-ui-host：已匹配后的界面定位修正

上轮保存的现场位于 `backup-v103-ui-host/`。服务记录 `captured touch; matched=yes` 与 `fingerprint matched at login window`，助手随后记录 `login UI inspected; pid=219 nodes=1 secure_field=no account_identified=no`，并放弃提交。指纹匹配和凭据传递已经真实通过；当时尚未向任何密码框写入。

新 `src/login_ui.m/.h` 在匹配后检查实际焦点进程，并枚举系统 loginwindow 包及 SecurityAgent 包内的认证宿主。宿主必须位于限定的系统包路径、UID 为 root 或系统 _securityagent，且实际运行代码满足 `anchor apple`。非 root loginwindow 的替代宿主还必须有明确的登录动作。界面需包含目标账户或可设置的用户名表单、唯一的安全密码框，且密码框可以写入并实际拥有焦点；条件不满足则继续保留手动登录。

遍历同时检查 AXChildren、AXWindows、AXFocusedWindow、AXMainWindow，以及实际焦点控件的窗口/父容器，处理不通过应用 AXChildren 暴露的窗口，并对重复或循环引用去重、限制深度和节点数量。提交先直接设置已确认的安全密码框，优先执行登录按钮的 AXPress；Return 备用事件仅发送至同一个已验证 PID，密码不会进入全局键盘事件流。诊断增加进程路径、UID、AX 子元素/窗口读取错误码和焦点 PID，不记录密码、模板或图像。

客户端现在使用 CoreFoundation 主循环处理主线程调度，登录前仍不初始化 AppKit。回归检查覆盖：应用缺失 AXChildren 但有 AXWindows、窗口重复与循环引用、遍历不读取字段值、伪造系统路径/错误 UID 拒绝，以及无 AppKit 下主调度队列运行。本机的 loginwindow、SecurityAgent 与 x86_64 认证 helper 均在正常系统上下文通过 Apple 签名验证；沙箱内的签名工具曾因无法正常使用系统信任服务返回假失败，因此该项以非沙箱结果为准。

安装后只更换客户端应用，凭据服务的二进制哈希保持不变，系统钥匙串无需重新配置。用户完成系统设置原生验证后，当前版本重新添加辅助功能；正式入口 root 检查为 `accessibility=yes`，凭据仍 `readable=yes keychain_status=0`。真实认证宿主是否已被本轮正确发现并完成登录，仍需退出登录后实测。版本 1.0.4 的新阶段日志用于定位实际错误，而非预先认定已修复。
