# reference/ 全量只读审计（2026-11-07）

- 审计对象：`/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/reference/` 下**全部**文件
- 实际文件数：**17 个**（任务描述写 16 个，多出的一个是 `睡眠问题现状总结-20261107.md` 本身）
- 审计方式：逐文件完整阅读（非 grep 抽样）；为核对 11-07 总结的溯源，另行只读了少量 `work/` 下的原始结果文档
- 本轮**零**电源动作：未执行 sleep/pmset/reboot/sudo，未改 EFI、驱动、NVRAM；只写本文件
- 证据分级用词：**已证实**（有原始记录）／**已否定**（有单变量实测）／**证据不足**（记录缺失或无法归因）／**无效对照**（条件未成立，不能用来排除）

---

## 0. 文件清单

| # | 文件 | 内容日期 | 类型 |
|---|---|---|---|
| 1 | 旧-暂停交接记录.md | 2026-10-27 | 历史交接 |
| 2 | 旧-睡眠问题复核与有限修复方案.md | 2026-10-27/28 | 历史方案 |
| 3 | 旧-Linux-results-analysis.md | Linux 数据 2026-10-28 | Linux 对照分析 |
| 4 | Issue结合本机证据与有限诊断方案.md | 2026-10-30（+10-31 追加） | 证据复核/诊断准入 |
| 5 | ASUS-K3502ZA-睡眠问题-AI接手提示词-20261031.txt | 2026-10-31 | 接手提示词 |
| 6 | 睡眠排查阶段总结-20261101.md | 2026-11-01 晚 | 阶段总结 |
| 7 | ASUS-K3502ZA-睡眠问题-交接文档-20261103.md | 2026-11-03 01:14 | 交接文档 |
| 8 | ASUS-K3502ZA-睡眠问题-AI接手提示词-20261103.txt | 2026-11-03 | 接手提示词 |
| 9 | ASUS-K3502ZA-睡眠问题-下一步推进方案-20261103.md | 2026-11-03 | 工程路线方案 |
| 10 | worker-pm-repair-README.md | 2026-11-03 | GPU worker 修复进展 |
| 11 | current-status.json | 2026-11-04 09:45 快照 | 状态总账（含历史细项） |
| 12 | ASUS-K3502ZA-睡眠问题-交接文档-20261105.md | 2026-11-05 凌晨 + 续接 | 交接文档 |
| 13 | ASUS-K3502ZA-睡眠问题-AI接手提示词-20261105.txt | 2026-11-05 | 接手提示词 |
| 14 | ASUS-K3502ZA-睡眠问题-AI接手提示词-20261105-续接.txt | 2026-11-05 | 接手提示词 |
| 15 | ASUS-K3502ZA-睡眠问题-交接文档-20261106.md | 2026-11-06 凌晨（v4 修正） | 当前主线（已被 11-07 部分覆盖） |
| 16 | ASUS-K3502ZA-睡眠问题-AI接手提示词-20261106.txt | 2026-11-06 | 接手提示词 |
| 17 | 睡眠问题现状总结-20261107.md | 2026-11-07 00:05 | 最新总结（本次对照基准） |

---

## 1. 逐文档摘要

### 1.1 旧-暂停交接记录.md（2026-10-27）
一次性暂停记录。当时执行的是**关闭实验 GPU 栈的无加速对照**（`config-control-no-gpu.plist`），结果是 `System sleep prevented by kPMChildPreventSystemSleep`，阻止者 `System sleep preventers: .Display_boot`，IORegistry 确认该节点是 `IONDRVFramebuffer`；随后触控板活动触发 full wake，全程同一 boot UUID，没有任何睡眠发生。结论明确：**这是"被阻止进入系统睡眠"的无效对照，不能用来排除 GPU**。另一条记录是加速模式 S1（`test-20261027-024208`）睡死重启、无新增 Panic。`pmset` 未改，`nvramfix=applied`。这是"无加速对照"问题的最早源头。

### 1.2 旧-睡眠问题复核与有限修复方案.md（2026-10-27/28）
早期最完整的"分层 + 停止条件"文档。核心判断：主线是定制 TGL 驱动与 ADL 显示/GPU 电源转换的适配缺口，但**无法细化到单一寄存器/设备**；完整睡眠从未被实机证明；S3 诊断版新 Hook 的 Panic 必须排除出原故障归因（RIP-relative 序言搬移问题）。证据分层表明确：`hwSaveNVRAM` 保留槽 Panic 已局部绕过 ≠ 睡眠修好；Linux 成功 ≠ 所有 macOS 驱动兼容；无加速对照无效；`native/fake × hibernatemode 3/0` 矩阵单独改都未修好，"重复矩阵没有价值"；约 3 秒亮屏是 DisplayWake 早退。代码审查点包括 `wrapSetFramebufferPowerState`（只改背光/软件状态、保留显示链路）、`prepareToEnter/ExitSleep/Wake` 强制状态 4、`wrapWaitForGpuIdle` 的 2 秒/30 秒跳过、`xeFwIdleWorker` 无阶段门控、以及新增跳板必须审查 RIP-relative。提出"最多两次有判别力的探索"，并给出三次连续成功的验收标准（>60 秒、同启动、功能全绿）。**本文档的停止条件思想后续被反复重申，但实际执行多次越界。**

### 1.3 旧-Linux-results-analysis.md（Linux 数据 2026-10-28）
同机 Linux（SystemRescue 6.18.41-1-lts，BIOS K3502ZA.312，i5-12500H，i915）对照。`s2idle` 与 `deep` 两轮 **boot ID 均为 `cdd9e220-d2eb-4f4e-8555-6eb61e334751` 不变**，成功计数 0→1→2、失败计数无增量；deep 路径有完整 "Preparing S3 / Saving NVS / Disabling non-boot CPUs / Low-level resume complete / Restoring NVS / Waking up from S3 / suspend exit"。FACP 与 macOS 读取的 FACP **完全相同**（`Flags 0x23c4f5`，`LOW_POWER_S0_IDLE_CAPABLE=1`），DSDT 同为 539567 字节、原始差异仅 15 字节（11 处 `_OSI→XOSI`、2 处 `PNLF→XNLF`、GPIO `_STA→XSTA`、校验和），未见 `_S3` 改写。结论：**硬件/固件具备 S3 能力**，但不能说固件与 macOS 完全兼容；剩余范围是 macOS 驱动、XNU/CPU 设备电源转换、休眠镜像、ACPI 兼容处理。记录限制：case 输出曾落在 `/tmp` tmpfs，跨复位留证不可靠。提出下一轮单变量 `hibernatemode 3→0`（仅接电）。

### 1.4 Issue结合本机证据与有限诊断方案.md（2026-10-30，+10-31 追加）
对上游 Issue #4 作者回复的逐条校准，是本项目"证据边界"最严的文档之一。已证实项：原始 `Kernel-2026-10-25-213752.panic` 栈含保留槽、`hwSaveNVRAM+0x16a`、`prepareToExitWake+0x121`；Linux 两轮 boot ID 相同；远端 77 行/76 样本，背光 130.72 µs 返回后仍传约 16 秒、最后样本到新内核约 34.48 秒缺口；失败报告明确要求忽略附带 stackshot。未证实项：无可靠整机睡/醒记录；无有效无加速对照；worker 缺 PM 准入/排空但无故障窗口证据；电源域/GGTT 所有权草稿未接入。实验污染项：S3 短 Hook 自引 Panic、旧无加速被 `IONDRVFramebuffer/.Display_boot` 阻止、AC/Battery 两轮条件不同。特别更正作者观点：`ngreenSched=4` 在本机被 `-disablegfxfirmware` 覆盖为实际 **5**；`prepareToExitWake` 属 wake 阶段是按状态机误读。结论：当前**零次睡眠测试**准入，先补离线门槛；失败码 1F 不提供致因栈。10-31 追加：02:16 与 02:20 两轮按 boot UUID 分开，后一轮直接 UEFI，仍无目标栈，停止原样重复。

### 1.5 AI接手提示词-20261031.txt（2026-10-31）
篇幅最长的"总纲"。除身份/授权外，关键内容：运行态与磁盘态不同（磁盘已回退原 784 基线 + BCSv9，内存仍跑 NoDrop 候选）；实际 scheduler 是 5 不是 4；六个必须保留的运行标记；1F 精确语义（`IOCPUSleepKernel` 在 `aee08b` 停原生看门狗、`aee0a9` 才重启，故无栈不证明硬件看门狗）；`AppleACPIPlatform` 在 `147c2c9/2ce` 给 RTC 消息 `e0000280` 才产生 1F，之后仍有 trace 尾段、`setupDateTimeAlarm`、ACPI 入口、早期恢复；`getCurrentDateTime` 等 UIP 循环无显式总超时，但**静态无界循环 ≠ 本轮实际挂点**；`DisableRtcChecksum=True` 可解释大量 `rtcWrite(ffff) error`，不要关保护；`rtc=2` 不是无扰动（额外读 256 寄存器、含 Status C 清读、改变时序），"不要再盲加 rtc 位"；RAM journal / RTC B0..B7 / PMTraceWorker / UART 四条新通道的准入缺陷；以及"每轮单变量、当次睡眠同意、失败无新增观测量就停"的纪律。

### 1.6 睡眠排查阶段总结-20261101.md（2026-11-01 晚）
把问题拆成六类：整机睡眠自行重启（缺精确故障位置）、1F 覆盖范围过大、原故障无现场栈、持久记录通道未覆盖故障复位、GPU 对照不完整、新出现可定位的**启动期除零 Panic**。两轮 RTC 对照记录：第一轮"保留原生 1F、跳过其后末段 wake 闹钟设置"→ 仍复位 1F；第二轮"恢复闹钟、只跳过一处原生晚期 1F 诊断调用"→ 仍复位。两轮是独立变量、未叠加、均已停止重试。除零 Panic 定位到 `fbTimingsWorker → hwCRTCToIODetailedTimingInformation+0x499`、驱动 RVA `0x6c0c7` 的 `divq %rcx`（RCX=0），调用前检查被被调函数重新读寄存器覆盖，属明确防护缺口。明确不把该启动栈冒充睡眠现场。

### 1.7 交接文档-20261103.md（2026-11-03 01:14）
完整交接。当前状态：完整睡眠未修复、根因未定、无成功记录；`-noig` 对照启动后只有鼠标无桌面、**实际睡眠 0 次**，不能算无加速对照；上一轮 Sleep0 候选睡后仍自动重启，随后两次 `-v` 启动失败、用户两次强制关机、第三次恢复。身份：boot `6AF00974…`、NG B366、config `3c09df02…`、六标记全过、除零保护 `(1,32,1,1,1,1,0,0)`。新增 §6：`enableVDDForAux` 被路由到 `void Gen11::releaseDoorbell()` 空函数（六字节 `55 48 89 e5 5d c3`，不设 EAX），原生两个调用者却读 EAX 并与 `kIOReturnTimeout` 比较；21 项字节/调用核对 + 8 种用户态寄存器复现，但**未证明某次 AUX 失败来自该遗留返回值**。§7 历史路线表把每条路线的"已有结果/解释边界"固定下来（NoDrop、旧 S3 Hook、旧 S4、RTC 闹钟旁路、1F 诊断旁路、RAM journal、B366 c808、Sleep0、noig）。§8 给出原生调用边界与观测限制，§9 给出接手顺序，§10 给出回退位置。

### 1.8 AI接手提示词-20261103.txt（2026-11-03）
对 1.7 的一页压缩。补充可执行信息：当前启动 `6AF00974…`（11-03 01:03:54，手动恢复）；NG SHA `3370310…`、config SHA `3c09df0…`；Sleep0 只留存 S2 序号 10/12，缺失 56/57 不能排除候选参与；noig 采集器的 `plistlib.InvalidFileException` 是**采集器空输出处理缺陷**，不是 panic，后续检查未执行、不可标通过；AUX 发现不证明睡眠根因，原生函数有对象前置条件/供电时序/HPD panic 分支，不能直接恢复或固定返回成功。授权：无新睡眠测试授权，noig 条件睡眠未用但资格失败后取消，不滚动复用。

### 1.9 下一步推进方案-20261103.md（2026-11-03）
把主线从"继续找故障现场"改为"先做可离线证明的 GPU 异步任务生命周期修正"。三个工作包：(1) 基于 B366 重建任务覆盖表（要求枚举所有 allocate/enter/callback/续挂/间接原生调用，逐项标可达性、所有者、访问域、锁、结束条件、取消方式）；(2) 真实 PM 绑定（A 句柄/引用/失败释放所有权，B 接到已核对的 WillSleep 显示通知链，C 取消/恢复/teardown 与迟到拒绝，D 并发与失败路径测试）；(3) 把可验证量前移但不伪造睡眠证据；(4) AUX/VDD 并行、不混入首个睡眠候选；(5) 取证支线限定为"一次有结论的 RTC 后置标记审查"，否则承认低层根因未知。给出决策表：同类复位且无干预完成证据 → 不宣称排除 GPU、不原样补测。**这是后续 11-03/11-04 多轮 worker 候选的方法论来源。**

### 1.10 worker-pm-repair-README.md（2026-11-03）
GPU worker 修复的实际进度。已完成：v71、forcewake idle、fbTimings 三类任务接到永久保存的 ONCE call 所有者；保留原周期（v71/FBT 50 ms，FW idle 首次 5000 ms 后续 100 ms）；FBT 成功或第 6000 次后不再续挂；任务句柄/IOService retain/取消等待有接口；新增 `beginPause/finishPause`；修复"最后一轮 body 与关闭并发"丢 Ended 的竞争；修正 ioreg 空输出处理。验证：完整构建 + 签名通过（审阅 UUID `3B211358…`，SHA `ccd12fa…`）；ASan/UBSan、TSan 各 13 组 + 300 轮暂停/恢复通过；内核对象编译通过但未执行；B366 任务清单 18 allocate / 22 enter / 0 cancel-free / 15 回调；原生 PM 46 项指令检查、GGTT 18 项、AUX 26 项。**边界：真实 PM 接入、teardown、硬件就绪均未接；当前 kext 不具备安装资格。** §"真实 PM 接入已收窄"列出 5 个硬问题：外层入口锁序、WillSleep 虚槽只是 ktrace、`startGraphicsEngine` 返回前已提交三次 stamp、GGTT 有多个写入者、AUX 同步旁路 `adlpDcExit` 无法靠取消 timer 封住。

### 1.11 current-status.json（2026-11-04 09:45 快照）
机器状态总账 + 案例台账，约 1791 行。顶层字段（`captured_local`、`boot_session`、`loaded_uuid=B366`、`sleep_tests_this_audit=3`）**明确被文档警告为会陈旧**，不能当当前状态。有价值的是分案例细项：`physical_efi_writes[]` 完整列出每一次物理 EFI 写入（RTC observer、native rtc=2、NoDrop、回退、kernel journal、stage-journal v3、RTC alarm control、RTC trace control、divguard、Sleep0、noig、ggtt-direct、fw-idle quiesce、fwquiet stopcontract）；`rtc_alarm_control_v1`/`rtc_trace_control_v1` 各一次睡眠均失败并已恢复；`stage_journal_v3` 失败复位后"页头从 byte0 起不匹配，case/boot/generation 与有效记录全部未恢复"；`ram_retention_qual_v1` 普通重启留存通过、故障复位留存 false；`two_machine_debug_20261104` 有线 SSH 通、**KDP 未资格**（远端 ARM Linux 无 LLDB、目标未观察 debugger provider）；`ggtt_reservation_audit_20261104` 34 项镜像检查、`all_writers_exclude_zero_proven=false`；另有 `stop_poweroff_guard_v1`、`worker_timer_lifecycle_20261102`、`short_return_current_trace_20261102`、`full_sleep_zero_v1`、`native_noig_control_v1`、`fw_idle_awake_quiesce_20261103`、`manual_sleep_fwquiet_20261103`、`fwquiet_stopcontract_20261103`、`manual_sleep_stopcontract_20261103` 等完整案例。**这是"做过哪些单变量实验"最完整的一份原始台账。**

### 1.12 交接文档-20261105.md（2026-11-05 凌晨，含续接 §9–12）
前半（§1–8）是当天凌晨的"突破性"记录：EC 状态机字段 + `GEN_PMCON` + 按键分界 + wake requests → 提出"macOS 睡眠序列未完成 ASUS EC 期望的状态转换确认，EC 等待超时后 warm reset"，并定位到 `AppleACPIPlatformExpert::smcReadyNotifierHandler` 的 `83 f8 03 72 54`（`cmpl $3`）→ 单字节改 `cmpl $1`，让 `fECSupportsDeepSleep` 在 SMC Generation=2 时也置位；boot-arg `-ngreenecdeepsleep` 门控。后半（§9–12）是**自我修正**：三组候选（EC 深睡、V71 去诊断、S3 末次 PM1 前 WBINVD）全部失败并回退；明确撤回 (a) CD58/0xE9 是同一状态双视图，(b) 仅凭 PMC 推断 warm reset/排除断电/证明进入 S3（普通重启 `0xd8fa3879` 与失败 `0xd8da3879` 只差 bit21 MEM_SR，旧位义有误），(c) "1F 早于 SLP_EN"（改为 1F 只能作阶段下界）。还记录 Linux deep S3 161/161 条跟踪、77 条 EC 窗口写全部在低层返回后、本轮覆盖路径内未抓到睡前 EC 写序列；以及 SMC 看门狗、iTCO、XNU SWD 要分开、`watchdog=0` 尚未制作。

### 1.13 AI接手提示词-20261105.txt（2026-11-05）
基于 1.12 前半的"执行指令版"：把 EC 深睡补丁写到一半的方案直接交给下一个 AI 去实现（solveSymbol → 入口+0xA4 → 校验 `{83 f8 03 72}` → `setKernelWriting` 改 1 字节 → `-ngreenecdeepsleep`）。硬边界包括"禁止在 kext start 上下文做 IOMemoryDescriptor 大窗口映射（会 panic）""引用 IOPCIDevice 必须声明 IOPCIFamily""布尔 boot-arg 必须带横杠""ioreg 整数可能为负要 `& 0xFFFFFFFF`"。判定标准含"补丁后 EC 字段=0x03 才算成功"。**这份提示词在当天晚些时候就被 1.12 §9–12 和 1.14 推翻，属于已过期文档。**

### 1.14 AI接手提示词-20261105-续接.txt（2026-11-05）
修正版指令。明确 §1–8 是历史、§9–12 才是最新；列出"已经做完的实验"（EC 深睡 v2 两次失败、Linux deep S3、V71 quiet、WBINVD 缓存写回、1F 只能作下界、PMC 位义修正）；给出 5 个可继续方向：核对回退基线、外置介质单变量对照（拔 RESCUE1302）、SMC 看门狗离线核对、区分最终 ACPI 回调/SLP_EN/低层唤醒入口、以及"不要重做缺少区分能力的试睡"。

### 1.15 交接文档-20261106.md（2026-11-06 凌晨，v3 + v4 修正）
当时主线。"一句话总结"：真实 S3 从未被成功唤醒，睡入后 5~10 秒即复位，S3 内任何唤醒源（RTC/键盘）均不生效，此前所有"能唤醒"都在 dark wake（睡入前 15 秒，CPU 未停）。提出唯一自洽假设：`SMCGeneration=2 → fECSupportsDeepSleep=0 → 进入 S3 时唤醒源未按要求武装 → 固件/EC 检测到无唤醒能力的 S3 后数秒复位`。给出睡眠/唤醒全链反汇编（`sleepPlatform → systemWillSleep → handleSleepKernelCallback → AcpiEnterSleepState(3) → AcpiHwLegacySleep → SLP_EN`，唤醒 `systemDidWakePhase1`，FACS 向量）；§5 实验台账（EC 深睡 v1/v2、`watchdog=0`、五卷外置介质清场、定时唤醒 2 轮、早退抓 PM timeout）；§6 下一步审计 S3 唤醒源武装。**文档开头的 v4 修正非常重要**：`Entering Sleep → 新内核 33–35 秒`含未知 POST 耗时 X，"5~10 秒"是 boot-lag 推断；`FIX_RTC` 写反了，bit6=1 表示 RTC 唤醒位**就在** PM1 固定寄存器空间，`RTC_EN`（PM1_EN bit10）才是正确目标。

### 1.16 AI接手提示词-20261106.txt（2026-11-06）
1.15 的压缩执行版。列"已确立核心事实"6 条（1F 是阶段标签、dark wake 15 秒、S3 内唤醒源无效、真实断电 5~10 秒、`fECSupportsDeepSleep=0`、已证伪勿重做清单），任务按序：反汇编 `AcpiHwEnableAllWakeupGpes`、`AcpiWriteBitRegister(6,1)` 位义、`updateWakeDevices`、对照 Linux 掩码；不足则做睡前 `PM1_EN/PM1_STS/GPE0_EN` 观测；证实后修 `RTC_EN`。成功标准：中期"S3 内 RTC 闹钟能唤醒"，最终"连续 3 次成功"。**这份提示词当天就被 `work/s3-wake-arm-audit-20261106/审计修正与驻留时间-20261106.md` 实质推翻两处**（见 §5）。

### 1.17 睡眠问题现状总结-20261107.md（2026-11-07 00:05）
最新总结。定义问题：S3 后约 4 秒冷复位、`SMC shutdown cause 5`、`Failure during sleep: 0x0000001F`、无 panic；Linux s2idle/deep 正常。§2 用 11-06 17:25 秒表给出 **S3 驻留 3.92 s**、复位→内核首条日志≈19.9 s，并修正"33–59 秒"是"睡前 15 秒 + POST 20 秒"。§3 已排除表：hibernation/standby、EC vendor 写 0x10/0x14/0x16/0x6C/0x70、EC GPE 0x6E、PCH CWDT 0x1854、RTC 闹钟（AIE=0）、powernap/proximitywake/womp、`DisableRtcChecksum`、RTC 晚期闹钟/1F 诊断旁路、hwSaveNVRAM、RAM journal。§4 开放项：GPU（无有效无加速对照）、平台侧 S3（`_PTS` 链无 EC 写、LPTS 只设 SLPX/SLPE）。§5 上游状态。§6 NootedGreen 静态风险（v71、xeFwIdle/xeRetry、fbTimings、AUX 亮度、enableVDDForAux）。§7 当前机器状态：boot `A724CC88…`、NG `8F881622…`（v3 EC-skip，applied）、pmset `hibernatemode 0 / standby 0 / powernap 0 / proximitywake 0 / womp 0`、`/var/vm` 空、EC0 `acpi-wake-gpe=110`、boot-args 含 `-ngreenasusecskip`、`-asusresetprobe`、`-asuswakearmcmos`、`-asuswakearmawake`、`rtc=2`。§8 路线 A（GPU PM 准入/排空，"唯一有静态证据"）、B（重设无加速对照，前提三条）、C（接受现状）、D（停止清单）。

---

## 2. 睡眠实验 / 对照总表

> 只收"有明确配置改动 + 实际执行"的轮次。同一案例多次重启不重复计行。判"有效对照"的标准：单变量、配置确实生效、目标路径确实被覆盖、结果可归属。

### 2.1 整机睡眠实验

| # | 日期 | 配置改动 | 结果 | 结论 / 边界 | 有效对照 |
|---|---|---|---|---|---|
| 1 | 2026-10-27 02:42 | 加速基线 S1 + `nvramfix` applied | 睡死、自动重启、无新增 panic | 基线失败，不是对照 | 非对照 |
| 2 | 2026-10-27 02:56 | 关闭实验 GPU 栈（软件 framebuffer） | `kPMChildPreventSystemSleep`、`.Display_boot`=IONDRVFramebuffer 阻止，**同一 boot、零睡眠** | 控制条件未成立，**不能排除 GPU** | **无效对照** |
| 3 | 2026-10-27~31（历史） | `native/fake × hibernatemode 3/0` 矩阵 | 单独改均未修好 | "重复矩阵没有价值" | 有效但判别力低 |
| 4 | 2026-10-31 13:15/13:26 | 原生 1F 保留 + UEFI 先读取证 | 自动重启；UEFI B0..B7=`000000000000001f`、原生 RTC=1F、root=31；13:31 root=0 | 1F 可在 OS 前读到；1F→0 差异未解释 | 取证非对照 |
| 5 | 2026-10-31 20:02 | `rtc=2` 原生 RTC 配对 | 20:06 请求、20:16 Entering Sleep、未手动唤醒即重启；UEFI/原生/root 三处 1F | 通道相容；无故障栈 | 取证非对照 |
| 6 | 2026-10-31 21:19 | **NoDrop**：`-ngreenrc6fwnodrop`，实际 `drop=0/route=1/leakdrops=0` | 21:21 睡眠→自行重启，1F | 单独关自定 FW 强制回收不足；不能排除整个 GPU/所有 worker | **有效单变量** |
| 7 | 2026-11-01 18:03 | stage-journal v3 RAM journal（8 Hook，默认不 armed） | 睡眠后自动重启；复位后页头 byte0 起不匹配，**有效阶段数 0** | RAM 通道不能跨该故障留存 | 通道无效 |
| 8 | 2026-11-01 21:29 | 保留原生 1F、**跳过其后末段 wake 闹钟设置** | 仍自动重启 1F | 单独旁路不足，不能排除整个 RTC | **有效单变量** |
| 9 | 2026-11-01 22:34 | 恢复闹钟、**只跳一处原生晚期 1F 诊断调用** | 仍自动重启；随后一次启动 `fbTimingsWorker` 除零 panic | 单独不足；并引入启动期污染 | **有效单变量** |
| 10 | 2026-11-02 15:13 | B366 + 除零保护（`c808`） | 自动复位、无新增 panic | 基线确认，除零保护不修睡眠 | 非对照 |
| 11 | 2026-11-02 23:08 | **Sleep0 C173**：FB0 的 `Sleep=0` 交回原生 `prepareToExitWake→prepareToEnterSleep` | 自动重启；随后两次 `-v` 启动失败、两次强制关机；S2 只留序号 10/12 | 未达修复目标；**缺失事件 56/57 不能证明候选执行与否** | **有效单变量**（参与性未证） |
| 12 | 2026-11-03 00:44 | 原生 `-noig`（只加 config，不换 NG） | Triage `3D Debug Info: 1 101` 命中分支，但**只有鼠标无桌面**；实际睡眠 0 次 | 资格失败，**不能排除 GPU** | **无效对照** |
| 13 | 2026-11-03 20:49 | `fw-idle awake quiesce` C854（60 s 清醒截止，纯软件） | 自动重启 | 只覆盖"清醒期 FW 看门狗"，不覆盖睡眠准入 | **有效单变量** |
| 14 | 2026-11-03 21:09 | `fwquiet stopcontract` 6D1A（原生 stop 契约，`native_calls=0`） | 自动重启，用户打断恢复 | shutdown 分支从未执行；不覆盖真实睡眠路径 | **有效单变量**（覆盖不足） |
| 15 | 2026-11-04 | `hibernatemode 25`（S4 对照） | 仍复位 | 只证明设置已改；**无现场证据表明镜像写完/走完 S4** | 有效但判别力低 |
| 16 | 2026-11-05 12:15/12:25 | **EC 深睡 v2**：`fECSupportsDeepSleep` 阈值 `cmpl $3→$1`，`-ngreenecdeepsleep`，applied | 两次睡眠失败；第二次形态变为**关机后按电源键重开**；日志仍 1F | applied 只证明机器码改写，未证明 SMC 回调先后/位实际置位 | **有效单变量** |
| 17 | 2026-11-05 | **V71 quiet** `244FC2BB`：跳过 quiet 模式 3 个诊断读，保留 V116/GGTT | 16:13:35 睡眠→16:14:08 新内核，1F；PMC A `0xd8da3879` | 去诊断读不足；不能排除 V71 其他部分 | **有效单变量** |
| 18 | 2026-11-05 | **S3 末次 PM1 前 WBINVD** `841317D2`：只在 S3+SLP_EN 时执行缓存写回再尾跳 | 16:36:13 睡眠→16:36:49 新内核，1F；PMC A/B `0xd8da3879/0x00062610` | 未证明失败现场到达跳板；36 s 是日志间隔非精确故障时间 | **有效单变量**（执行未证） |
| 19 | 2026-11-05 | `watchdog=0`（SMC） | `ShutdownWatchdogEnabled Yes→No` 已实查，仍失败 | SMC 看门狗不是本次复位发起者 | **有效单变量** |
| 20 | 2026-11-06 01:54/02:01 | RTC 闹钟 +2 s / +4 s（以为落在 S3 内） | 未醒、复位 | **事后证明时点计算错误**，闹钟落在 S3 入口前/复位前后 | **无效对照** |
| 21 | 2026-11-06 17:35 | RTC 闹钟 T+23（S3 入口后约 1.8 s，复位前约 1~2 s） | 未醒，约 3.9 s 复位 | 时点已正确；只剩两种可能：闹钟未写进硬件（AIE=0）或写了但唤醒路由失败 | **有效单变量** |
| 22 | 2026-11-06 18:19 | 无闹钟 + WDT 读回 | 仍复位；WDT `EN=0/TOV=0/STS=0/raw=0x2000`；PMC A `0xd8da3879` | **Intel OC WDT 假说被排除**；复位更像冷复位/断电 | **有效单变量** |
| 23 | 2026-11-06 20:57 | **SSDT-EC-PRW**（EC0 `_PRW`→GPE 0x6E，`acpi-wake-gpe=110`） | 仍 3.92 s 冷复位 | GPE 0x6E **不是充分条件**；EC 键盘 SCI 本就不是唤醒源 | **有效单变量** |
| 24 | 2026-11-06 21:23 | **EC skip v1**（只跳 0x10），HID 在线 | 睡眠后约 1 s 被 HID 唤醒，**未冷复位** | 首次同 boot 睡/醒；"3.92→10–20 s"的归因未证实 | 部分有效（被 HID 干扰） |
| 25 | 2026-11-06 21:37 | **EC skip v2**（跳 0x10/14/16/68，phase1+phase2） | 仍冷复位；`skip-count` 缺失 | 无法区分"钩子执行了但没用"与"钩子没执行" | **证据不足** |
| 26 | 2026-11-06 22:00/22:02 | **EC skip v3**（钩 `gatedHandleSystemStateTransition`） | 两次真正进 S3，2 s 内被键盘唤醒，**无复位**；`skip-count` 仍缺失 | 钩子 **inert**（`0x173 bit0=0` 提前 return）；同时证明 **S3 可进入、短唤醒可行** | 非故障测试 |
| 27 | 2026-11-06 22:19 | `hibernatemode 0`、`standby 0`、删 sleepimage、IORegistry `Hibernate Mode=0/Standby=No` | 仍冷复位；PMC A `0xd8da3879`、WDT 0 | hibernate/standby **不是充分原因** | **有效单变量** |
| 28 | 2026-11-06 23:58 | `powernap 0 / proximitywake 0 / womp 0`（叠加 hib0） | 仍复位 | 不是网络/邻近/定时唤醒 | **有效单变量** |
| 29 | 2026-11-06（11-05 计划） | 五卷外置介质全弹（ExternalMedia=0） | 仍失败 | 外置介质及其端口组合**被排除** | **有效单变量** |
| 30 | 2026-11-07 00:00（当前） | v3 EC-skip 常驻但 inert；SSDT-EC-PRW 保留；pmset 仍 hib0 | 无新睡眠测试 | 当前运行态已非文档基线 | 非对照 |

### 2.2 资格 / 通道类（未睡眠，不能算睡眠结论）

| 日期 | 项目 | 结果 | 能/不能说明 |
|---|---|---|---|
| 2026-10-31 | `ASUSRTCObserve` 独立观察 | 路由/UUID/长度正确，但 `start_calls=0`、记录为空 | 加载时机未覆盖 RTC 启动；不能当 RTC 全零 |
| 2026-10-31 | `rtc=2` 原生日志 | 三处 1F 匹配 | 通道相容；非无扰动 |
| 2026-11-01 | kernel journal 普通重启 | 内核写 wired 页跨**普通重启**可读回 | 不等于故障复位可留存 |
| 2026-11-01 | stage-journal v3 普通启动/映射 | 通过 | 晚期上下文/故障留存未通过 |
| 2026-11-02 | S2 用户态记录器 | 同 boot 可留事件 50/53/55 | 复位后 IORegistry 丢失 |
| 2026-11-04 | 复位探针 v3.3 | GNVS→PWRM `0xFE000000`→GEN_PMCON + EC 共享内存 `0xFE0D0000` 192 KiB 快照 | 已常驻；只读；有踩坑史（start 上下文映射 panic、缺 IOPCIFamily） |
| 2026-11-04 | 双机有线 SSH | en0 `192.168.5.129`，SSH 通 | 可用于只读采集 |
| 2026-11-04 | KDP | 框架在（`IOSkywalkNetworkKDPPoller` 全 `__cxa_pure_virtual`），190 个 kext 无具体后端；本机只有 USB 网卡 | **KDP-over-USB 不可行，建议关闭不再投入** |
| 2026-11-03/04 | GGTT direct repair / reservation | 启动运行通过，`repairs=0/errors=0`；`all_writers_exclude_zero_proven=false` | 工程有效，睡眠未修 |
| 2026-11-04 | 复位原因寄存器定位 | `PWRM+0x1020/0x1024`；EC RAM 复位源字节偏移**未定位** | 通道存在，偏移未定 |

### 2.3 测量类（不是实验）

- **2026-11-06 17:25 秒表**：按睡眠 T+0 → Entering Sleep T+15.00 → 电源灯灭 T+21.18 → 灯亮 T+25.10 → 新内核首条日志 T+45.0 ⇒ **S3 驻留 3.92 s**、复位→内核约 19.9 s。单次测量，"灯灭=S3 入口"是假设（灯由 EC 控制，可能早于 SLP_EN 数毫秒~数秒）。
- **2026-11-06 01:54/02:01 统一日志反推**：Entering Sleep → 新内核 33.0/35.0 s，**减去未知 POST X** 才是驻留；17:25 实测给出 X≈19.9 s，与 3–5 s 驻留自洽。

---

## 3. 已试过并失败 / 已排除清单

> 分三类：**[否]** = 有单变量实测否定；**[限]** = 只否定了该分支/该实现，不能扩大；**[无]** = 无效对照或证据不足，不能当排除。

### 3.1 电源策略 / pmset
| 项 | 证据 | 判定 |
|---|---|---|
| `hibernatemode` 3/0 矩阵（native/fake） | 早期多轮，单独改均失败 | **[否]** 重复无价值 |
| `hibernatemode 25` | 11-04 仍复位；无镜像写完证据 | **[限]** 判别力低 |
| `hibernatemode 0 + standby 0 + 删 sleepimage` | 11-06 22:19 仍冷复位，IORegistry 确认生效 | **[否]** |
| `powernap 0 / proximitywake 0 / womp 0` | 11-06 23:58 仍复位 | **[否]** |
| `standby`/`StandbyNoDelay` 假说（11-06 v3 提出"安全睡眠即断电"） | 22:19 关掉后仍复位 | **[否]** 假说已死 |
| 固定 60 s 定时器 / "睡眠维持期才关机" | 4 s 驻留实测 | **[否]** 是 boot-lag 误读 |

### 3.2 EC
| 项 | 证据 | 判定 |
|---|---|---|
| EC 深睡 `fECSupportsDeepSleep` 阈值补丁 v1/v2 | 11-05 两次失败，第二次变关机 | **[否]** 但"关机形态变化"未解释 |
| EC vendor 写 0x10/0x14/0x16/0x6C/0x70（v1/v2 skip） | v1 无复位但 1 s 被 HID 唤醒；v2 仍复位且 `skip-count` 缺失 | **[无]** 不能区分钩子是否执行 |
| `gatedHandleSystemStateTransition`（v3） | `0x173 bit0=0` → 函数直接 return；`skip-count` 从未出现 | **[限]** 只证明该入口 inert，**不证明 phase1/2 不写 EC** |
| CD58 / 0xE9 作为睡眠状态 | 成功 S3 中 0xE9：睡前 0x03、醒后 0x00；0xE0 事务还向 CD58 地址提交 0xE7 | **[否]** 不是成功标志 |
| EC GPE 0x6E `_PRW` | 11-06 20:57 加上后仍 3.92 s 复位 | **[限]** 不是充分条件；EC 键盘 SCI 本非唤醒源 |
| 盲写 EC 任何字节 | 从未执行 | **[禁]** 明确禁止 |

### 3.3 RTC / CMOS
| 项 | 证据 | 判定 |
|---|---|---|
| 跳过晚期 wake 闹钟设置 | 11-01 仍复位 | **[否]** 单独不足 |
| 跳过一处 1F 诊断调用 | 11-01 仍复位 + 启动除零 | **[否]** 单独不足 |
| `rtc=2` 当作修复 | 只是 IOLog 位，额外读 256 寄存器、含 Status C 清读 | **[否]** 非无扰动 |
| `DisableRtcChecksum` 与 `rtcWrite(ffff)` | OpenCore 四处补丁 + 原生四处校验点匹配，属预期拒绝 | **[否]** 不是根因，不要关保护 |
| RTC 闹钟 +2/+4 s（11-06 凌晨） | 未醒 | **[无]** 时点错误 |
| RTC 闹钟 T+23（11-06 17:35） | 未醒 | **[限]** 只排除"闹钟已武装且能唤醒"；未测 `RTC_EN` 终点值 |
| CMOS `AIE=0, SET=0` | 睡后/重启后快照 | **[限]** 说明用户态 `pmset schedule wake` 未武装 CMOS；不排除 RTC 固定事件唤醒路由 |

### 3.4 ACPI / 低层 / 固件
| 项 | 证据 | 判定 |
|---|---|---|
| "1F 早于 SLP_EN" | 11-05 已撤回；11-06 改为"after last point of entry to sleep" | **[否]** 旧推断作废 |
| "1F = RTC 返回" / "1F = 没进 S3" | 1F 写在 `setAlarmEnable(e0000280)` 内，之后仍有 trace 尾段/闹钟/ACPI 入口/早期恢复 | **[否]** 1F 只是阶段下界 |
| "1F 早于 SLP_EN 所以不是固件" | 同上，不能推出 | **[否]** |
| 仅凭 `GEN_PMCON` 断言 warm reset | 11-05 已撤回；普通重启与失败只差 MEM_SR | **[否]** 旧位义错误 |
| `fECSupportsDeepSleep=0 → 唤醒源未武装` | 11-06 反汇编修正：`=0` 反而调用 `setGPEWakeEnable`，`=1` 才跳过；RTC 固定事件不看该位 | **[否]** 推理链已断 |
| `AcpiWriteBitRegister(6,1)` 是 ACPI_EN / RTC_EN | 修正：bit-register 6 = `ACPI_BITREG_WAKE_STATUS`（清 WAK_STS）；RTC_EN 是固定事件 4 → `AcpiEnableEvent(4)` → bit-register `0x0c` | **[否]** 旧理解错误 |
| S3 末次 PM1 前 WBINVD | 11-05 仍 1F | **[限]** 未证明到达跳板 |
| 早期 S3 短 Hook（`IGScheduler5::systemWillSleep`） | RIP-relative 序言未重定位，自引 panic | **[否]** 污染，禁止复用 |
| 旧 S4 PMWorkerGate | 同启动 `sleepCalls=0`、随后缺口 | **[限]** 未证明参与 |

### 3.5 GPU / NootedGreen
| 项 | 证据 | 判定 |
|---|---|---|
| 整个 GPU 栈关闭 | `IONDRVFramebuffer/.Display_boot` 阻止整机睡眠 | **[无]** 不能排除 GPU |
| 原生 `-noig` | 只有鼠标无桌面，0 次睡眠 | **[无]** 不能排除 GPU |
| 保留 9A49 spoof、只停用 NootedGreen | 未修补 TGL 驱动可能匹配/panic；`-ngreenNoMetal` 非真实选项 | **[禁]** 不安全 |
| NoDrop（关 FW 强制回收） | 10-31 仍 1F | **[限]** |
| V71 quiet（去 3 个诊断读） | 11-05 仍 1F | **[限]** |
| fw-idle awake quiesce（60 s 清醒截止） | 11-03 仍复位 | **[限]** |
| fwquiet stop contract | 11-03 仍复位，shutdown 分支未执行 | **[限]** |
| GGTT direct repair / reservation | 启动通过，`all_writers_exclude_zero_proven=false` | **[限]** 工程未完成 |
| Sleep0 C173（交回原生准备） | 11-02 仍复位 | **[限]** 参与性未证 |
| D13TC2 / BCS / UI / 光标 / AUX 亮度 / NVRAM 绕过 | 日常功能正常 | **保留项，不是睡眠修复** |

### 3.6 唤醒源 / 外设
| 项 | 证据 | 判定 |
|---|---|---|
| 外置介质（五卷全弹 / RESCUE1302） | ExternalMedia=0 仍失败 | **[否]** |
| USB 内核断言 | 历史有 `PreventSystemSleep=0`，USB 断言非充分原因 | **[无]** 未做严格单变量 USB 全拔 |
| 网络/邻近唤醒 | womp/proximitywake=0 仍复位 | **[否]** |
| 键盘唤醒 S3 | EC0 无 `_PRW`，GPE 0x6E 未被声明；按键回桌面都在 dark wake 或 S3 前 2 s | **[否]** 不是 S3 唤醒源 |
| 电源键 | PWRB 走 control-method，是独立固定事件候选 | **开放**，未做 S3 内电源键专项 |

### 3.7 取证通道
| 项 | 结果 | 判定 |
|---|---|---|
| 失败后直接 UEFI 首读 | 多次，无目标 SWD 栈 | **[否]** 不再原样重试 |
| RAM journal / stage-journal v3 | 故障复位后页身份不匹配，0 有效事件 | **[否]** |
| RTC B0..B7 标记 | 字段所有权/恢复未资格 | **[无]** 不安装 |
| 原生 PMTraceWorker 复用 | 取 +28 互斥锁、改 detail/阶段、同步 RTC 回调 | **[无]** 不合格 |
| UART / DBG2 | 只声明 0x3F8，物理引脚/电平未核验 | **未验证** |
| KDP 双机 | 无具体 poller 后端；USB 网卡无法在停机上下文轮询；远端无 LLDB | **[否]** 建议关闭 |
| 统一日志 / SSH / 用户态 S2 | 不能保证 CPU 停机前最后事件或跨复位留存 | **[限]** 只作辅助 |
| 复位探针 v3.3 | 只读映射 GEN_PMCON + EC RAM，已常驻 | **有效**，但 EC 复位源偏移未定位 |

### 3.8 看门狗
| 项 | 证据 | 判定 |
|---|---|---|
| SMC `watchdog=0` | 参数生效（Yes→No），仍失败 | **[否]** |
| PCH CWDT（I/O 0x1854） | `EN=0 TOV=0 STS=0 raw=0x2000`，多轮一致 | **[否]** |
| Intel OC WDT | 失败后无 CARDRESET/TOV | **[否]** |
| XNU SWD / `swd_panic=1` | `IOCPUSleepKernel` 在低层窗口停看门狗；无栈不证明硬件看门狗 | **[限]** 窗口内无栈是预期 |
| Linux iTCO 30 s heartbeat | 只是初始化输出 | **[否]** 不能归因 macOS |

### 3.9 无效对照汇总（重点：不能拿来"排除"）
1. 10-27 全关 GPU 栈 → 被 `IONDRVFramebuffer` 阻止。
2. 11-03 原生 `-noig` → 无桌面，0 次睡眠。
3. 11-06 凌晨 RTC +2/+4 s → 时点算错。
4. 11-06 EC skip v2 → `skip-count` 缺失，无法判断钩子是否执行。
5. 11-02 Sleep0 C173 → 候选参与性未证（事件 56/57 缺失不能反证）。
6. 11-05 EC 深睡 v2 → 只证明机器码改写，未证明 `fECSupportsDeepSleep` 实际置位。
7. 11-05 WBINVD → 未证明到达跳板。
8. 11-04 hibernatemode 25 → 无镜像写完/S4 路径证据。
9. 所有"按 30 秒闹钟"的轮次 → 在本机 4 s 驻留下必然落在复位后。

---

## 4. 未解决 / 待验证的开放问题

### 4.1 故障机制
1. **4 s 复位是谁发起的？** `SMC cause 5 = software initiated shutdown` 与"内核在 S3 零执行、无 panic"在语义上未对齐：是 EC 把某种平台复位也记成 5，还是 macOS 在睡前某处写了关机原因？无记录。
2. **复位类型**：`GEN_PMCON_A` 正常 `0xd8fa3879` vs 失败 `0xd8da3879`（仅 bit21 MEM_SR 由 1→0）多轮可复现，但 11-05 已撤回"warm reset"解释；`SUS_PWR_FLR/PWR_FLR/GBL_RST_STS` 位义与 BIOS POST 清零限制仍未定论。**这是唯一跨复位稳定可读的硬件量，却没有被系统化解释。**
3. **最终 ACPI 状态参数**从未观测：`handleSleepKernelCallback(state)` 的 state 0/1/2/3 未知；S3 诊断版名字 ≠ S3 硬件证据。
4. **SLP_EN 是否真的写出**、写出后 CPU 是否真停：没有现场证据。
5. **早期 CPU 恢复入口**（FACS 向量、`systemDidWakePhase1`）在失败轮从未观察到。
6. **1F 的精确覆盖范围**仍有尾段：`setAlarmEnable` 返回后的对象/`+b3`/`+120` 检查、`setupDateTimeAlarm` 的 UIP 等待与回读重试、低层入口、早期恢复。静态无界循环存在，但未证明本轮实际执行到哪。
7. **EC 睡眠状态机**：`prepareForSystemSleepPhase1/2` 是否被调用、0x10 的 S_STATE 写 0x2 还是 0x3、0x68 wake-events 值——全部未在运行时确认。v3 只证明 `handleSystemStateTransition` inert，**没有覆盖 phase1/2**。
8. **Linux `acpi_ec_suspend` 的 stop/start 序列**在 macOS 是否有等价物（`interrupt blocked / event blocked / EC stopped / EC started`）——离线反汇编未完成。
9. **SMC/EC 与 4 s 超时的关系**：EC 是否有"等待 macOS 确认"的状态位与 4 s 超时？`CD58` 语义未定，禁止盲写。
10. **dark wake 15 s 边界**：11-06 提出，11-07 用 1–2 s 取代，历史"8 s/15 s 按键正常回"至今没有统一解释（见 §5.1）。

### 4.2 唤醒源
11. **`RTC_EN`（PM1_EN bit10）在 S3 终点是否为 1**：静态路径说"会置 1"（固定事件 4 → `AcpiEnableEvent(4)`），但从未运行时读回。
12. **`GPE0_EN/GPE1_EN` 终点掩码**：只知 105/109/111 有声明、110 是后加的；没有终点值。
13. **`pmset schedule wake` 是否写 CMOS**：17:35 轮 `AIE=0`，cmos 探针结果未在 reference 中闭环。
14. **电源键是否能从 S3 唤醒**：未做专项。

### 4.3 GPU / 驱动
15. **有效无加速对照**仍未完成：需要"有可用桌面 + 原生 FB + 无 IONDRVFramebuffer 阻睡 + 真实 S3 进出"四条同时成立。
16. **GPU worker 的 PM 准入/排空/恢复就绪**：v71、xeFwIdle、xeRetry、fbTimings、AUX 亮度、`adlpDcExit` 同步旁路——离线所有者模型有，真实绑定无。
17. **GGTT 多写入者共同所有权**：`all_writers_exclude_zero_proven=false`；`legal_FB_VA0_consumer_found=true`。
18. **AUX/VDD 契约**：`enableVDDForAux→void releaseDoorbell` 返回寄存器不完整；对象 C40/E62/D60 生命周期、PPS 所有权、失败清理未证实。
19. **GPU 是否参与 4 s 复位**：由于无有效对照，仍**既不能排除也不能坐实**。

### 4.4 取证 / 方法
20. **跨故障复位的可靠持久通道**：RAM journal 失败；RTC B0..B7/PMTraceWorker/UART 均未资格；NVRAM 故障块为空。
21. **EC 复位源字节偏移**：未定位（`0xFE0D0000` 起 192 KiB 内）。
22. **X（复位→内核首条日志）的独立测量**：17:25 推算 19.9 s，仅一次，未用普通重启秒表复核。
23. **KDP**：已判断不可行，但"固件复位绕过内核"这一前提仍只是推断。
24. **当前基线身份**：11-07 运行时是 v3 EC-skip（`8F881622`）+ SSDT-EC-PRW + 多个新 boot-arg，已非 11-03/11-05 的 B366/`2CF51524` 基线；六标记未在 11-07 复核。

---

## 5. 与《睡眠问题现状总结-20261107》对照

### 5.1 矛盾（同一事实两种说法，必须二选一或补证据）

| # | 11-07 总结的说法 | 其他文档/原始记录 | 性质与建议 |
|---|---|---|---|
| C1 | §3："EC 睡眠 vendor 写 0x10/0x14/0x16/0x6C/0x70 …… **macOS 根本不写**、Linux 也不写 → EC 写不是根因" | `work/s3-wake-arm-audit-20261106/ec-prw-sleep-test-20261106/结果与判读.md` §6：反汇编显示 macOS **会**写 0x68（总是）、条件写 0x14/0x16，`gatedPrepareForSystemSleepPhase2` **会写 0x10 的 S_STATE（0x2/0x3）**；并称这是"当前最可疑的 macOS 特有 EC 协议交互" | **硬矛盾**。11-07 的"不写"只来自 `handleSystemStateTransition`（v3，已证 inert）；phase1/2 是另一条路径，v1/v2 曾试图跳过但 `skip-count` 缺失，v2 文档明确写"无法区分执行/未执行"。**11-07 把"某入口不写"扩大成"macOS 不写"，结论不成立。** |
| C2 | §3："EC 写不是根因" | v2 判读：`skip-count` 未出现**是因为复位后 IORegistry 丢失，不能证明 phase1/2 执行**；v1 轮"3.92→10–20 s"归因未证实 | **证据不足被判成已排除**。应改为"未验证"，而不是"不是根因"。 |
| C3 | §2/§3：S3 驻留 3.92 s，"HID 在线 1–2 s 被唤醒 → 没到故障点 → 存活" | 11-05 §3 表格："8 s 键正常回；15 s 键正常回；不按键 20–60 s 复位"，并据此说"唤醒路径通、是等待超时"；11-06 §2.2 又把这些解释为 dark wake | **未解决的三次改口**。8 s 可用"睡前 dark wake"解释，15 s 正好压在 Entering Sleep 线上，无法用"1–2 s"解释。11-07 静默删掉 8/15 s，未说明为何失效。 |
| C4 | §3："任何 10–20 秒/30–60 秒改善都是 POST/时钟误差" | v2 判读："v1（只跳 0x10）把复位从 3.92 s 推迟到 10–20 s"；v3 判读又说这是"时序/测量噪声" | **记录间已互相矛盾**，11-07 单方面裁定为噪声，但没有给出时钟/POST 误差的定量依据。若是真延迟，则 EC 写有因果信号；若是噪声，需解释 v1 为何无复位。 |
| C5 | §4.2："0x1F 表示平台没有走正常 resume 路径（通常是固件复位而不是恢复）→ 指向平台侧" | 10-31 提示词：1F 写在 RTC 处理内部，之后仍可能有 trace 尾段/闹钟/ACPI 入口/早期恢复；11-05 §10.3：1F 只能作阶段下界；11-06 §2.3：1F 是"after last point of entry to sleep"，**不证明 SLP_EN 未写出** | **过度解读**。11-07 把上游的一句话重新上升为"平台侧"，与 10-31/11-05 的"1F 覆盖太宽、不能定位"直接冲突。 |
| C6 | §3："RTC 闹钟：CMOS AIE=0, SET=0 → 没有闹钟在跑 → 不是原因" | 11-06 17:35 轮：闹钟 T+23 已在 S3 内，仍不醒；短窗口判读给出两种可能：①闹钟没写进硬件 ②写进了但唤醒路由失败；11-06 审计还明确"`RTC_EN` 终点值从未读回" | **排除了 ①，却把 ② 一起排掉**。AIE=0 只能说明用户态闹钟未武装；不能排除固定事件 `RTC_EN`/唤醒路由。 |
| C7 | §7：当前 pmset `hibernatemode 0 / standby 0 / powernap 0 / proximitywake 0 / womp 0` | 11-05 §9 明确"pmset hibernatemode 已回退 3（已核对）"；11-04 探针收据也写"已回退 3" | **不是矛盾，是状态漂移**：11-06 测试后没有回退 pmset。任何后续"基线对照"都必须先确认这一项。 |
| C8 | §7：当前 NG `8F881622`（v3 EC-skip，applied），boot-args 含 `-ngreenasusecskip` | 11-06 交接 §7：磁盘 = config `33a06894…` + 驱动 `3180915c…`（UUID `2CF51524`），"无实验参数" | **状态漂移**（v3 安装于 11-06 21:55，晚于该交接 10:36，所以时间上可解释，但**当前已不是文档基线**）。11-07 未复核六项修复标记。 |
| C9 | §3："`DisableRtcChecksum` 已为 true → 不是 RTC 校验和" | 10-31 §9：`DisableRtcChecksum` 解释的是 `rtcWrite(ffff) error` 的来源，本身就是预期行为 | 表述正确但**容易被误读成"RTC 已排除"**；它只排除"校验和写失败"，不排除 RTC 任何唤醒路径。 |
| C10 | §5：上游"0x1F 指向平台侧 S3，而不是 GPU 睡眠回调"被当作支持 | 10-30 Issue 文档：作者观点"只能作为候选解释"，本机 GPU/平台/恢复三者仍未区分 | 11-07 把"上游观点"与"本机结论"混为一谈。 |
| C11 | §8A：GPU PM 准入/排空是"**唯一**有静态证据的方向" | 11-03 方案/worker README：有静态证据，但**真实 PM 绑定未接、不可安装**；且 11-07 §4.1 自己说 GPU"既不能排除也不能坐实" | **内部张力**：一边说不能定位 GPU，一边把 GPU 列为唯一方向。 |
| C12 | §2 表格："电源灯熄灭（真正进入 S3）21.18 s" | 无其他文档给出"灯灭=SLP_EN"的验证；灯由 EC 控制 | 这是**假设**，不是测量。3.92 s 应写成"约 4 s（±1–2 s）"。 |

### 5.2 遗漏（其他文档有、11-07 没有）

| # | 遗漏项 | 出处 | 为什么重要 |
|---|---|---|---|
| O1 | **`GEN_PMCON_A/B` 全部数据**（`0xd8fa3879` vs `0xd8da3879`，MEM_SR） | 11-05 §10、11-06 WDT/EC-PRW/hibernate-off 判读 | 唯一跨复位稳定、可重复的硬件量；直接关系"冷复位/断电 vs 热复位"。11-07 只在 PCH 看门狗一行提了 `EN/STS`，完全没提 PMC。 |
| O2 | **`fECSupportsDeepSleep` 链条已被反汇编否定** | `work/s3-wake-arm-audit-20261106/审计修正与驻留时间-20261106.md` §2 | 11-06 交接把它当"当前唯一自洽根因"，11-07 既不提它、也不记录"已推翻"。新 AI 可能重新捡起这条已死的假设。 |
| O3 | **`AcpiWriteBitRegister(6,1)` = 清 WAK_STS，不是 ACPI_EN/RTC_EN** | 同上 §1 | 11-06 交接 §6.2 的审计点是错的；11-07 没纠正。 |
| O4 | **EC 深睡 v1/v2 整个实验**（含第二次"变关机"的形态变化） | 11-05 §10、11-06 §5 | 是一次独立的单变量 ACPI 补丁失败；"关机形态"可能与"冷复位"是不同失败模式，值得保留。 |
| O5 | **SMC `watchdog=0` 失败**（Yes→No 已实查） | 11-06 §5 | 11-07 只写 PCH CWDT，容易被误以为"看门狗还没查过"。 |
| O6 | **外置介质五卷清场失败** | 11-06 §5 | USB/外置介质这条已排除，11-07 未列。 |
| O7 | **V71 quiet、S3 WBINVD 两个候选失败** | 11-05 §10 | 都是 GPU/低层单变量，11-07 的"停止清单"没有，容易重复。 |
| O8 | **KDP 双机不可行** | `work/KDP传输资格深挖结论.md`、current-status `two_machine_debug_20261104` | 11-07 完全没提，新 AI 可能重新投入。 |
| O9 | **复位探针 v3.3 与 `PWRM+0x1020/0x1024` 通道** | 11-05 §2.1、`work/复位原因寄存器定位.md` | 这是当前少数"已常驻、只读、跨复位"的通道；11-07 的 §7 只提到 `-asusresetprobe` 在 boot-args 里，没说它读什么。 |
| O10 | **`rtc=2` 的扰动性质** | 10-31 §6B、11-06 审计 §5 | 额外 256 寄存器读、Status C 清读、改变时序；11-07 把它当普通基线参数列出。 |
| O11 | **`-v debug=0x100` 造成的 boot-lag 与日志误读史** | 11-06 v4 修正 | 11-07 修正了"33–59 秒"，但没提 `-v` 是 boot-lag 的来源之一。 |
| O12 | **`-asuswakearmcmos` / `-asuswakearmawake` 的资格状态** | 11-06 cmos-candidate | 11-07 说"只读探针，可保留"，但 reference 内没有它们的普通启动资格/读数闭环记录。 |
| O13 | **六项必须保留的修复标记** | 11-03/11-05/11-06 | 11-07 §7 没有复核 `asus-bcs-build` 等六项，也没说当前是否仍全过。 |
| O14 | **`swd_panic=1` 与 XNU SWD 窗口** | 10-31 §7、11-05 §11.3 | 解释"为什么无栈"的关键；11-07 只说"无 panic"。 |
| O15 | **旧 S3 短 Hook / 旧 S4 门控的污染边界** | 10-31 §5、11-03 §7 | 11-07 只在 §5 提 RIP 相对问题，没有"禁止复用"的完整列表。 |

### 5.3 我可能重复做过的实验（按风险排序）

| 风险 | 11-07 的建议/倾向 | 历史上已做过的同义实验 | 后果 |
|---|---|---|---|
| **高** | §8A：把 v71 / xeFwIdle / xeRetry / fbTimings / AUX 亮度纳入统一 PM 准入/排空（"唯一有证据方向"） | NoDrop（10-31）、V71 quiet（11-05）、fw-idle awake quiesce（11-03）、fwquiet stop contract（11-03）、GGTT direct（11-03）、Sleep0 C173（11-02）——**六次 GUI 侧单变量全部失败** | 若不做"这次与之前六次有何不同"的说明，就是第七次同类实验；且真实 PM 绑定至今未接，仍不可安装 |
| **高** | §3：EC 写"不是根因"，暗示不必再查 | v1/v2 的 `skip-count` 缺失 → 从未证明钩子执行；phase1/2 的 0x10 写从未被覆盖 | **不是重复风险，而是"漏掉唯一有静态证据的 EC 路径"**：可能把尚未验证的机制误判为已排除 |
| **中** | §3：hibernation/standby"不是原因" | 10-27 矩阵、11-04 hib25、11-06 22:19 hib0/standby0 —— **至少四轮** | 已充分；再测无信息量。11-07 的停止清单已包含，尚可 |
| **中** | §3：powernap/proximitywake/womp 已排除 | 11-06 23:58 已测 | 已充分；不要再叠加 |
| **中** | §3：RTC"没有闹钟在跑 → 不是原因" | 11-01 两轮 RTC 旁路、11-06 三轮闹钟 | **风险是反向的**：可能因此放弃"`RTC_EN` 终点读回"这个从未做过的有效观测。应区分"闹钟未武装"与"唤醒路由未验证" |
| **中** | §8B：重设无加速对照 | 10-27 全关栈、11-03 `-noig` —— 两次无效 | 若只重复 `-noig` 必然再失败；必须先解决"有桌面 + 无 IOND RV 阻睡" |
| **低** | §3：RAM journal 不可用 | 11-01 stage-journal v3 | 已充分；不要换地址/加页重试 |
| **低** | §3：PCH 看门狗已排除 | 11-06 WDT 读回 | 已充分 |
| **低** | §4.1：GPU 无有效对照 | 同上 | 结论正确，但不应成为"再做一次 GPU 参数"的理由 |
| **需注意** | §8C：接受现状（关机/只关显示器） | 旧-修复方案"短期可落地使用方式" | 是合理止损，不是修复；不应与"已修复"混淆 |

### 5.4 对 11-07 总结的总体评价

- **正确的部分**：4 s 驻留的测量与"33–59 秒是 boot-lag"的修正是本项目最重要的一次判读纠错；hibernatemode/standby、powernap、PCH WDT、`-noig`、IONDRVFramebuffer、RAM journal 的排除都有原始记录支撑；"不要在没有新增观测量时反复睡眠"的纪律正确。
- **被高估的部分**：①"EC 写不是根因"——证据只支持"`handleSystemStateTransition` inert"，不支持 phase1/2；②"1F 指向平台侧"——与 10-31/11-05 的"1F 覆盖太宽"冲突；③"RTC 不是原因"——只排除了闹钟，没排除固定事件唤醒路由；④"GPU 是唯一有证据方向"——与"GPU 既不能排除也不能坐实"自相矛盾。
- **被低估/遗漏的部分**：`GEN_PMCON` 跨复位数据、`fECSupportsDeepSleep` 已被反汇编否定、EC phase1/2 的 0x10 写、KDP 已判死、复位探针通道、`rtc=2` 扰动、六项修复标记、当前基线已漂移。
- **最危险的单一风险**：新接手的 AI 读到 11-07 后，会认为"EC 已排除、RTC 已排除、只剩 GPU"，从而**第七次**去做 GPU worker 单变量实验，同时错过"EC phase1/2 终点值"和"`RTC_EN` 终点值"这两个从未观测、且能被现有只读探针回答的量。

---

## 6. 只读建议（不涉及任何电源/EFI 动作）

1. **先做"基线复原核对"**：确认当前 NG 是 `8F881622` 还是 `2CF51524`、六标记是否全过、pmset 是否仍 hib0、SSDT-EC-PRW 是否仍加载。任何新实验前必须先固定基线，否则结果不可归属。
2. **把 `GEN_PMCON_A/B` 做成每轮必采项**：它是唯一跨复位稳定、且已有探针通道的量；11-07 应补回。
3. **把"EC phase1/2 是否执行、0x10 写 0x2 还是 0x3"作为下一离线审计的唯一问题**：v3 只覆盖了 `handleSystemStateTransition`，不要用它否定 phase1/2。
4. **把"`RTC_EN`（PM1_EN bit10）终点值"列为待观测**，与"闹钟是否武装"分开；前者从未测过。
5. **在 11-07 文档上直接加"已被推翻/已过期"标注**：至少标注 `fECSupportsDeepSleep` 假设、1F 的"平台侧"措辞、"EC 根本不写"措辞，避免下一任 AI 继承过度结论。

---

*本文件为只读审计产物，未修改 EFI/驱动/pmset/NVRAM，未执行 sleep/reboot/sudo。*
