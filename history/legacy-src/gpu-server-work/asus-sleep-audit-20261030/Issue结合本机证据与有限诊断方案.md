# ASUS K3502ZA：Issue #4 与本机睡眠证据复核

核验时间：2026-10-30，Asia/Shanghai。本轮新增睡眠、熄屏、重启次数均为零；没有修改物理 EFI、系统驱动、NVRAM 或 pmset。只读挂载两个内部 EFI 的尝试均失败，未进入写入或修复流程。21:59追加：用户重新插入UMaster后，已按分区UUID核对并完成完整EFI备份。

**用户最新约束：取消固定测试次数上限；保留现有BCS修复和相关代码。每轮仍需明确假设、单一变化、回退和停止条件，每次睡眠仍须当次明确同意。取消次数上限不授权自动或重复电源测试。**

**结论：作者提供了合理的分流思路，但没有提供本机根因或可直接采用的睡眠修复。现有资料仍不能区分晚期睡眠入口、低层平台转换和早期恢复失败。当前不具备下一次睡眠测试的准入条件。**

## 1. 实际读取与当前身份

已读取工作目录的 S2/S3/S4 交接与源码；BCS v9 实际源码、构建产物、历史部署 EFI/config；原生调度器选择/工厂反汇编；显示 PM 隔离工程的最新记录；远端采集原始 JSONL、原始失败报告；Linux 原始 identity、observation 和 suspend 日志。五份早期 Power ZIP 已在桌面归档中找到，逐文件读取并记录哈希，没有重新运行其中脚本。

本轮采集目录：`evidence-20261030-215056`。运行身份来自本轮 sysctl/kmutil/IORegistry，不沿用旧 current-status。

| 项目 | 本轮核实 |
|---|---|
| 系统 | macOS 26.7.1 / 25G241 |
| 启动时间 | 2026-10-30 20:53:08 +0800（sysctl） |
| Boot session UUID | 3463B3D8-1602-42F8-8DCD-460D96132596 |
| NootedGreen 加载 UUID | **FDC78ED0-A570-377B-ABE7-4048557E38ED** |
| 实际版本标记 | **v9-bcs-legacy-optin**，legacy-route=Yes |
| NVRAM 局部绕过 | asus-sleepdiag-nvramfix-state=applied |
| D13TC2 | asus-d13tc2-state=applied-21-sites |
| 实际 scheduler | 本轮 BCS lifecycle 事件51读取字段值 **5**；不是从 V44 或参数推断 |
| 参数 | 有 -disablegfxfirmware、ngreenSched=4、-ngreenasusbcslegacy；**没有 -ngreenasusbcsorder** |
| 电源 | AC，电池100%；AC/Battery hibernatemode均3、standby均1 |
| 其他电源配置 | Battery powernap/proximitywake=0；AC均1；display sleep均0；本轮未改 |
| 当前断言 | PreventSystemSleep=0；有USB内核断言及IODisplayWrangler，不能直接当失败根因 |

`asus-sleepdiag-build=s2-v10-base` 是被后续版本继承的属性，不能据此称当前加载纯 S2。同理，当前包含 D13TC2 修正，但并非历史独立 D13TC2 二进制。

源码位置：`../asus-bcs-legacy-v9/source/src/NootedGreen/kern_gen11.cpp`。该目录构建产物与运行 UUID 相同，构建产物 SHA256 为 `0c113eb5d250dddd11acd2cffa94cfc4b3b13aeeb42e6e9c17bf673fe65807df`；不能把这当作活动内核每一字节的重新读取。TGL accelerator/framebuffer 的磁盘 UUID 均与本次加载 UUID 一致，分别为 BA3AA1C0-FE6B-33B3-9D85-73F848394E3D / B96A8448-9D17-3F78-B76D-15A0B359A9A0。

历史 v9 stage/config.plist 已读取，SHA256 `326648154675984502cb8102e781077a6e9a7ea9566defc66e8d74cfcd59668f`，boot-args 与本轮相符。它是历史部署副本，**不是本轮从物理 EFI 新备份出的配置**。

最初采集时历史UMaster分区不在场；用户重新插入后已找到UUID 44850DE5-5A93-43B2-AAC9-C455AF6047E4，USB、FAT16，本次枚举disk3s4，已挂载/Volumes/OC。没有按旧disk编号定位。完整EFI已复制至`umaster-baseline-20261030-215955/EFI`，207文件、53,309,142字节，源复制前、备份、源复制后三份清单逐文件一致；归档为同目录UMaster-current-EFI-rollback.zip。NG二进制UUID/哈希、config哈希和实际boot-args均匹配本次运行。没有写入物理EFI。

两个内部EFI分区的只读挂载失败是先前观察，不再阻碍UMaster备份；也不据此认定内部EFI损坏。IODeviceTree路径指向macOS boot.efi/APFS，固件路径仍未独立锁定唯一OC来源；目前成立的是“UMaster配置/二进制与运行身份一致，已取得可追溯回退副本”。

dmesg 普通读取失败；sudo -n 需要密码而退出，没有取得本次完整内核环形日志。统一日志已只读保存。这是证据限制，不能写成“没有内核异常”。

## 2. Issue 哪些适用，哪些需要修正

已重新打开 [Issue #4 作者10月30日回复](https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe/issues/4#issuecomment-6514310527)。作者自身整机睡眠仍未完成；其 XPS 实验、ASUS 的反馈与作者的推断必须区分。

| 作者观点或建议 | 与本机证据结合后的处理 |
|---|---|
| Tahoe 上相同 hwSaveNVRAM 保留槽 Panic | 支持共同的接口兼容问题；本机仍保留已生效的单调用点绕过，不能扩大为跳过整个函数 |
| 0x1F 指向平台侧而非 GPU callback | 只能作为候选解释。失败码不提供致因栈，GPU未正确收尾、平台转换失败和早期恢复失败仍未区分 |
| 先关闭实验 GPU 栈做对照 | 思路有价值，但旧软件 framebuffer 阻止睡眠，控制无效；必须先证明对照能进入整机睡眠 |
| 对照同样0x1F就归为ACPI/RTC/USB | 若控制有效，只能说明实验GPU栈不是失败的必要条件；仍需排查其他驱动/存储/平台路径，不能仅凭该结果在三个候选中定位 |
| 按入口、恢复、eDP检查 | 接受阶段化方法；当前优先补齐入口晚期至恢复早期的证据，不先假定已经睡下再诊断内屏 |
| ngreenSched=4意味着scheduler4，查看V44 | 本机不成立：原生populateAccelConfig后续覆盖为5，本轮运行字段再次确认。保留-disablegfxfirmware，不切未验证GuC路径 |
| prepareToExitWake列在wake阶段 | 按本机原生状态机更正：Wake2→Sleep0是ExitWake→EnterSleep；恢复Sleep0→Wake2是ExitSleep→EnterWake。阶段由状态转换确定 |
| RTC/USB及多项pmset建议 | 不批量采用，没有本机致因证据。hibernatemode0历史已失败，也不重做该矩阵 |
| XPS恢复后eDP黑屏/watchdog | 是该机经验，不证明本机等待期间的自动重启已经到达eDP恢复 |

Issue 的早期无加速启动建议还指出：TGL系统文件存在时，保留9A49 spoof却停用NootedGreen可能让未修补TGL驱动匹配；`-ngreenNoMetal`不是实际选项。不能用它们制作安全对照，也不采用卸载系统驱动作为本轮方案。

## 3. 已证实、未证实、实验引入的问题

**已证实**

- 原始 `Kernel-2026-10-25-213752.panic` 实际调用栈包含保留槽、hwSaveNVRAM+0x16a、prepareToExitWake+0x121。原文已保存为 `evidence-20261030-215056/original-entry-panic.txt`。当前源码只将目标+0x164处六字节调用替换为返回Unsupported；其余错误处理与释放保留，本轮运行属性为applied。
- Linux 两轮 boot ID 都为 cdd9e220-d2eb-4f4e-8555-6eb61e334751；s2idle有entry/exit，deep有S3准备、NVS保存、Low-level resume、NVS恢复及S3唤醒链，均有用户正常屏幕/输入观察。证明这台硬件可完成这些路径，不证明macOS兼容。
- 远端原始文件有77行、76个样本；同轮FB0背光返回耗时130.72微秒，随后仍传输约16秒。最后样本到新内核启动约34.48秒缺口没有覆盖，不能从最后事件定位故障函数。
- 失败报告明确要求忽略附带stackshot；其中swd新启动自身的栈不是前次故障现场。20字节占位与无栈导出逻辑吻合，捕获/压缩/持久化哪个环节缺失仍未知。
- 默认wrapSetFramebufferPowerState在适用的FB0转换保留显示链路、只改背光与软件状态；完整显示挂起/恢复仍有实现缺口。D13TC2单独没有实现可靠整机睡眠。
- 当前scheduler为5；v4屏障候选已不在本轮运行参数中。v9是后续不同实验，历史记录有启动后推进及用户日常功能确认，不能把v4失败结论套到v9。

**未证实**

- 没有可靠macOS整机睡眠并正常恢复记录；Entering Sleep文本、短黑屏、Caps Lock、约3秒被DisplayWake打断均不足以验收。
- 两次等待期间自动重启不能进一步证明是在已完成S3后重启；用户未手动唤醒也不排除系统先开始了自动恢复。
- 无有效macOS无加速睡眠对照；不能排除GPU，也不能已定位GPU。
- 静态源码的后台worker缺少共享PM准入/排空契约：v71EmrEnforcer首次MMIO前没有阶段门控，mmioValid在访问后才检查；xeFwIdleWorker可访问硬件、改ForceWake引用并周期重排队。这些是实际风险，尚无故障窗口证据证明参与此次重启。
- 电源域/DC/ForceWake/原生写入统一所有权草稿仍未完成运行接入与锁序资格，编译或模拟通过不能当作可安装条件。
- 原始归档包含其他时期的NVMe/GPU等Panic；未与目标睡眠轮次建立同启动、同时间关联，不用于解释本次故障。

**实验引入或污染的证据**

- 已撤回S3诊断短函数Hook的RIP-relative序言搬移问题高度符合独立Panic；不把它当原故障，也不再复用。S3在这里是版本名。
- 无加速旧控制的IONDRVFramebuffer/.Display_boot是控制资格失败，不是一次有效“无GPU仍睡死”。
- AC与Battery两轮条件不同，不构成严格单变量比较。
- S4已撤回；“恢复到S2”等旧状态被后续D13TC2、BCS版本取代，不作为当前身份。

## 4. 最少测试次数的推进与停止条件

当前阶段是**零次睡眠测试**。先完成以下离线/只读门槛，不以试机代替它们：

1. 已完成UMaster的全量EFI副本及文件清单、匹配运行身份，并保存两种电源域配置。此后每次准备候选均重新检查源未变化；身份不一致即停止准备，不盲目覆盖。
2. 将当前v9明确登记为固定基线，保留日常图形/声音/触摸修复及NVRAM绕过。不要为了“回退BCS v4”安装v8：当前没有v4参数，v8本身是旧失败路径。若未来要更换基线，单独完成正常启动身份核验，不能与同轮睡眠诊断一起改。
3. 离线判定无加速控制是否能避免旧软件FB阻止项。停用整个GPU栈是一个有明确配置差异的组合控制，会同时改变accelerator和framebuffer；不能声称它仅隔离scheduler。更窄的“保留TGL FB、阻止accelerator附着”尚无合格实现，不能靠现有inert参数假装完成。
4. 补齐可跨失败保留的阶段证据方案。用户态/SSH不会覆盖真正挂起后的现场，不能原样重测远端采集；只开启ApplePanic也不能制造缺失的栈。任何新增路由需审计实际跳转长度、相对指令、对象寿命与锁序；临界路径不得增加文件/NVRAM写入或同步等待。无法做到就停在离线阶段，不导出实验性PM草稿。

满足门槛后，先提出一轮有资格的分流或阶段诊断。**不预设累计次数上限**；是否继续由本轮证据决定，每一轮单独准备并取得当次同意。相同失败且无证据增量时暂停该路线，先补观测或重审假设，不能靠剩余次数或取消次数限制来原样重复。

| 步骤 | 唯一待回答的问题 | 继续/停止条件 |
|---|---|---|
| 0：普通启动核验 | 候选身份、设备匹配、断言和回退是否合格 | 对照未启动、意外加载TGL、软件FB阻止睡眠或日常必需功能异常：取消睡眠，不算有效控制结果 |
| 1：合格的无实验GPU栈控制，一次 | 能否完成整机睡眠和正常恢复 | 每次先向用户展示具体配置差异、时间窗口与恢复办法并取得当次同意；固定AC、外设和pmset。若再次仅闪屏/被输入打断/相同阻止项，停止，不原样补测 |
| 分支A：控制完整成功 | 故障是否依赖实验图形配置 | 支持集中图形路径，但不能区分accelerator/FB或具体函数；下一步只凭新增阶段/栈选择一处修正 |
| 分支B：控制有效且同样重启 | 实验图形栈是否为必要条件 | 停止GPU参数试错；按本轮新证据审查其他设备与低层转换，不直接批量改RTC/USB |
| 后续：逐轮定点修正或阶段诊断 | 一处有依据的变化是否改变故障阶段 | 前一轮无新栈/有效分流/阶段增量则暂停后续硬件测试。继续前先解决证据缺口；任何新增Panic疑似诊断污染，立即撤回该候选并重审 |

若控制始终不具备资格，步骤1取消；优先完成晚期留证的离线工程，不能以无效控制占用一次硬件试错。

每次测试单独保存boot UUID、加载UUID、参数和电源来源；测试前标记、重启后尽早取dmesg/统一日志/pmset/新增报告。原始时间戳保留时区；旧PDT文件名不能直接按上海时间比较。最近远端测试对应上海2026-10-29 13:55前后。

建议首次有效挂起观察窗口90秒，只允许一次预定人工唤醒动作，之后最多观察60秒；若自行重启立即结束，若无恢复由用户按事先约定处理，不自动重试、自动重启或强制取Panic。窗口长度是止损界限，不是对正常硬件时间的断言。若取得新进展，是否需要下一次测试重新评估并当次征得同意。

通过标准是同启动身份下可确认的完整挂起/恢复、合理唤醒来源及桌面实际可操作，恢复后加速、光标、亮度、音频及视频功能可用。首次成功后才讨论少量稳定性验证，不提前宣称修复。

回退由用户自行安装已核验的完整v9基线EFI；不热卸载GPU/Lilu，不写物理EFI或系统驱动。当前已导出准确基线回退包；对照资格与晚期留证工程仍未完成，因此本轮**没有导出供安装的睡眠候选，也没有请求进行睡眠测试**。后续睡眠修改只在隔离副本实施，BCS相关源码与修复保留。

## 5. 材料定位

- 当前证据：本目录 `evidence-20261030-215056/`；关键为system.txt、loaded.txt、runtime-properties.json、decoded-existing-traces.json、pmset-custom.txt、pmset-log.txt、reports-index.json。
- 早期五份ZIP：`/Users/a123456/Desktop/ASUS诊断归档-2026-10-29/睡眠与电源诊断/`；逐文件清单在early-archives-read.json。没有在原下载位置找到，但不是全机缺失。
- Linux包：同名ZIP在已搜索位置未找到，实际读取的是`/Users/a123456/Downloads/ASUS-LinuxSleep-20261028-023939Z/`及其历史副本。
- 早期脚本：`/Users/a123456/Downloads/collect-asus-power-v2.sh`；实际已读，未执行。
- S2原脚本：`/Users/a123456/Documents/Codex/2026-10-26/files-pasted-by-the-user-asus/outputs/ASUS-Sleep-Diagnosis/S2/sleep-case.py`；只作历史参考，未调用其测试入口。
- 最新显示PM资料：`/Users/a123456/.codex/.chatgpt-projects/g-p-6aca5e7ac40c8191ae0ab9282e13a2da/work/asus-display-pm-adapter-20261028/`。
- 原生scheduler证据：`../asus-bcs-20261030/scheduler-selection-and-override.asm`与scheduler-factory.asm。

本报告没有把Issue作者的推断提升为本机事实；没有把BCS、光标、视频故障与睡眠统一归因。下一步的工程优先级是取得有资格的分流或晚期现场，当前配置层盲试停止。


## 2026-10-31 采集更新

已按 boot UUID 分出两次睡眠：02:16 后先进入 macOS；02:20 第二次后直接进入 UEFI，用户确认两次均未手动唤醒便自行重启。后一轮采集顺序有效，但无可读目标睡眠栈。02:19 的 0x1F 报告只属于前一轮；后一轮尚无归属明确的新失败报告。停止原样重复，转离线阶段覆盖与独立通道资格审查。详见：

/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/preboot-capture-v1/cases/sleep-clean-20261031-021546/after-20261031-022943/本次采集结论.md
