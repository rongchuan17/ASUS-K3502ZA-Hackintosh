本轮候选只完成源码、编译和离线验证，未安装，也没有执行睡眠、熄屏或重启。

现有停止引擎包装器在原生函数返回后，会把此前保存的 RCS RING_CTL 重新写入，并强制设置启用位。精确 TGL 加速器的 `setPowerState(0)` 也调用这个停止入口，因此原代码没有区分这条降电调用与其他调用。本候选只对该处原生调用跳过这一次启用写入，保留预处理、BCS drain、PERCTX、错误处理、CSB 以及其他调用的原行为。这是一个有静态依据的修复假设，尚未证明参与实际失败的睡眠。

识别条件是显式参数 `-ngreenasusstopoff` 与既有 ASUS 参数、TGL UUID BA3AA1C0-FE6B-33B3-9D85-73F848394E3D、完整 Mach-O 命令边界、可执行段和代码节几何、停止入口原字节、状态选择分支，以及调用窗口字节均匹配。通过已有 routeAll 后才启用；包装器用 frame 0 返回地址匹配唯一的 RVA 0x2AA6F。没有新原生入口 Hook、原生文本写入、PM 通知、等待、计时器或额外 MMIO。不满足识别条件时保留原行为。另一个直接调用来自 IntelAccelerator::stop(IOService*)，返回 RVA 0x26463，保持原行为；并非已证明的 free 或 reset 调用。

当前机器实际 AuxiliaryKernelExtensions.kc 中，TGL 的首选地址及文件偏移均为 0x20000，不能假设独立文件中的零基址。已提取只用于测试的文本字节，与独立驱动核对上述窗口，均一致。分析用 .bin 不可安装或加载。首次独立文件检查版本与中间编译保留为历史草稿，最终结果只采用 candidate-build 与 checks/verification.json。

验证结果：完整 NG 编译与严格签名通过；ASan/UBSan 在独立文件和实际缓存文本两种输入上通过，合计拒绝 20220 处损坏输入，检查 200000 组策略输入。6 次分离内存中的原始 CALL 与绝对入口 JMP 执行确认返回地址分类，执行的仅为测试存根，没有运行原生硬件代码。编译反汇编确认包装器读 frame 0 返回地址；仅增加两个头文件和 kern_gen11.cpp 的列举改动，反向撤销列举改动后与上一份候选源码完全一致。没有新导入符号，已有 BCS/UI/GGTT 和显卡时序除零防护源码保留。

最终离线模块 UUID：1593CA95-FE58-32CF-868D-8A316AE8DC19。SHA256：5385bf540834c7039c30e52dfe91a18c4cf8cb3ead01677c92eee67a4a3ee0b3。只读状态 debug.ngreen_asus_stop_poweroff 的 ABI 为 8 个 uint32 加 4 个 uint64，64 字节：version, bytes, requested, validated, enabled, error, reserved0, reserved1, entries, poweroff_entries, poweroff_exits, skipped_restores。计数属于当前启动的近似原子快照，不能跨失败复位留存。validated/enabled 仅说明识别和准入；计数为零不能证明执行过，也不能算睡眠通过。

仍有三项实机缺口：当前未证明失败睡眠执行过这个 setPowerState(0) 调用；驱动停止及恢复对本机硬件的效果未验证；用户补充的“10 秒内按内置键盘可恢复、瞬间红屏”必须保留，不能因一次启动正常就认为快速返回路径正常。设备降电也可能在未完成平台睡眠时发生，不能把该调用地址当作整机已进入 S3 的证据。此候选尚未达到直接安排睡眠试验的状态。

磁盘当前仍为上一份已获授权的显卡时序除零防护 B3665127-95AA-3C4A-8E14-FA46D01A8263；当前运行仍是旧 784060C7-220C-3635-81E9-9C359651EDD8，启动 B19A44D9-44EC-4A55-9DEB-FE0354F7D8B3。上一份候选的普通启动资格仍未进行，不能跳过它把两份未验证改动合并声称单变量验证。此次没有准备或执行安装器、EFI 包、config 修改或回退操作；本候选没有取得物理安装或睡眠授权。用户“暂不重启”的要求继续生效。

代码：[ASUSStopPoweroffPlan.hpp](/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/stop-poweroff-guard-v1/project/src/NootedGreen/ASUSStopPoweroffPlan.hpp)、[运行接入](/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/stop-poweroff-guard-v1/project/src/NootedGreen/ASUSStopPoweroffRuntime.hpp)。[差异](/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/stop-poweroff-guard-v1/checks/source.diff)、[离线验证](/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/stop-poweroff-guard-v1/checks/verification.json)、[早期按键线索](/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/early-key-wake-observation-20261102/结论.md)。
