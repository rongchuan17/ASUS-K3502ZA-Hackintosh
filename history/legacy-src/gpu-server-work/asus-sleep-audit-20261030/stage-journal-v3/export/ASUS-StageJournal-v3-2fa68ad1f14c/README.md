# ASUS K3502ZA 独立阶段日志 v3：普通启动资格候选

2026-11-01，Asia/Shanghai。状态以 candidate-manifest.json 和实际安装回执为准。本项目默认未安装、未武装，没有睡眠授权。它用于缩小睡眠故障范围，睡眠修复仍待实机阶段证据。

已完成的前置资格：上一 case 的内核自有 wired 页在一次用户确认的普通重启直达 UEFI 路线下，4096 字节全部读回；当前系统已回原 NG/BCS/UI 基线。这不证明故障复位留存。本候选不使用上一轮物理地址。

## 新增内容与扰动

独立 ASUSStageJournal.kext，bundle ID org.asus.sleep.StageJournal，需 `-asusstagejournal`。不替换 NootedGreen，也不改 BCS、UI、D13TC2、GGTT 或 NVRAM 绕过源码。原 rtc=2、DisableRtcChecksum、系统驱动和 pmset 保持基线。config 语义仅增加一条 Kernel/Add 和一个启动参数，MinKernel=MaxKernel=25.6.0。

模块新增一页自己分配、准备并持有至 reset 的低于4GiB wired RAM；加入8处原生转发入口：acpi_sleep_cpu、acpi_idle_kernel、ACPI callback、RTC trace 以及 Legacy/Extended/两类 ACPI 写入函数。所有返回路径都转发原函数一次，写入函数只按核对过的原生调用点筛选；不增加 RTC、NVRAM、端口或 GPU MMIO 操作。模块、页、额外调用帧和缓存刷新会改变内存布局与时序，因此仍需要普通启动实机资格及日常功能确认。

初始化不安装 PM 通知、定时器，不发起睡眠、重启、关屏或唤醒请求。默认只产生 Ready 记录，未武装的转发入口不记录阶段。`debug.asus_stage_arm` 是单次捕获接口；安装和普通启动采集脚本从不写它。未来每次睡眠仍须取得对应明确同意。

## 记录与原生恢复

80-byte header 和每条80-byte record 都绑定 case UUID、实际 OS boot UUID 和启动时生成的随机 generation。4KiB 页初始化、刷新后才发布；每次追加先写内容/CRC并刷新，再写末尾 commit 并刷新。不覆盖已用槽；保留一个末槽记录故障。重入或容量耗尽停止捕获，不等待，不自旋。CRC不是认证，也不证明任何复位方式一定保留内存。

先记录最终 callback 参数，再观察目标 RTC 1F 的进入/返回、Legacy/Extended 路径、既有 sleep-control 写入参数及返回，以及最外层 sleep_cpu/idle_kernel 返回。S3 的原生恢复会恢复保存的 RSP，允许跳过内层正常返回；解码器明确接受该路径，不把缺少内层返回判为挂死。最外层返回也可能发生在睡眠失败时，不能当作已睡着/已正常唤醒。

输入文件是144 bytes（安全描述+不可变身份header），新读取报告4344 bytes。UEFI reader 不执行 Seed；只在目标当前为空闲 conventional RAM、成功 AllocateAddress 认领并再次核对归属后，读取一页、释放、保存报告。可变事件页不能用旧 known-pattern reader 判读。空白、损坏或 STOP 只能说明未取得合格证据；不能用缺失事件反推挂点。

## 实机普通启动必须通过的门槛

- UMaster 分区 UUID 44850DE5-5A93-43B2-AAC9-C455AF6047E4 与 USB 祖先链匹配；现有293个EFI文件有独立内容快照。
- 加载新模块 UUID、kernel/RTC/ACPI/Lilu 原 UUID、实际参数及六项原有修复标记匹配；页面归属、case、boot、generation 和 pristine Ready 记录匹配。
- 8处完整原生前导码、路由去向和 trampoline 回跳目标匹配，3个写入筛选调用点匹配；不复用旧短函数 Hook。
- 普通上下文验证 IdlePML4 与精确 kernel pmap 结构关系、原生根物理地址、自有页首尾物理地址、新模块可访问段、trampoline 和当前内核栈页。晚期不调用查页表接口、不临时切换 CR3、不造私有页表。映射检查失败即不允许 arm；status 的 mapping_error 给出失败组。
- 用户确认从 UMaster 直接进入 macOS，光标、拖窗、亮度、声音、触摸、视频正常。

本地 Lilu SDK 附带二进制 UUID 与实机不同。构建仅使用其头文件和 plugin_start；所需导入都在实机 Lilu 中找到，KextInfo/RouteRequest 关键偏移另由实机12处字节核对。没有把版本号相同或导出符号存在称为完整 KPI/ABI 装载成功；普通启动将核实这一点。

主机测试使用内存/原函数替身，包括 longjmp 模拟原生恢复跳过包装帧，绝不调用真实电源函数。编译使用禁 SIMD/MMX/浮点、禁 red-zone 和禁尾调用选项；最终机器码另核对每条返回路径的转发次数、晚期调用图和栈使用。具体通过数和哈希见 build-audit.json、checks/all-checks.json。

## 本轮拟请求的授权范围：一次普通启动，零睡眠

1. 助手获准后，仅在核对过的 UMaster 增加新 kext、独立工具目录和根目录回退 config 文件，最后替换 OC/config.plist。原有文件除了 config 均保持字节一致；保存写前/写后清单。不自动重启。
2. 用户进行一次手动普通重启，从 UMaster 直接进入 macOS。助手先只读运行 collect_startup.py，核对上述门槛，并取得当前日常功能确认。此步骤不 arm、不睡眠，不运行 reader。
3. 如通过，按本轮对应授权用 collect_startup.py --apply --functions-confirmed 保存本启动输入到 UMaster，再将磁盘 config 原字节恢复为快照基线并核对完整EFI。运行中的探针和页面继续保留，仍未武装；新 kext 文件作为未启用副本留在磁盘。该文件回退不热卸载模块。
4. 如任一门槛失败，保存状态和原始数据，按对应回退范围恢复 config；不做睡眠、不在相同 case 下反复重启试错。具体恢复脚本 restore_config.py 默认只读，--apply 只恢复本轮原 config。
5. 普通启动资格完成后，再根据实机结果单独准备并请求一次睡眠捕获的明确同意。此包的安装/普通重启同意不授权写 arm、睡眠或第二次电源动作。

## 回退与验证限制

工作目录 backup/EFI 保存本轮293个原有文件，校验内容SHA256。根目录回退文件名、候选哈希、安装目标及来源见 candidate-manifest.json。macOS不可用时，可在正确 UMaster 的 UEFI Shell 以该回退文件恢复 EFI/OC/config.plist；只恢复这个文件，不覆盖整个EFI。

此前 OC 版本未完全确认；ocvalidate 1.0.7 的基线和候选若仍有相同12项既有问题，只能说明没有新增这些检查问题，不能声称全校验通过。

没有新的实机睡眠结果。任何故障恢复后读取必须绑定本启动输入/回执，直接UEFI且先于其他系统；完整保存 STOP 和原文。本 case 单次使用，不覆盖输出、不扫描历史地址、不重复运行 reader。
