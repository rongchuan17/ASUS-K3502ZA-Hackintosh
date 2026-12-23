# hibernatemode=0、默认背光绕过分支测试

用户观察：尝试唤醒后画面卡死，Caps Lock有反应，随后手动强制关机；不是本轮自行重启。
实际测试S2/tests/test-20261027-200413；只有接电hibernatemode3→0。after成功后已恢复3，电池/其他pmset配置保持。

实时证据：20:04:37请求；20:05:02 FB0 fake-off；20:05:03因HID活动返回并fake-on；用户态心跳持续到20:06:42，119条。明确证明冻结期间部分用户态与内核继续执行，不能称整机已睡死。
根域gen2本意ON_STATE→SLEEP_STATE，实际FINISH为ON_STATE→ON_STATE，cap9→9；记录DarkWake from Invalid、HID full wake；未捕获低层ACPI/S3进入/恢复阶段。不能凭Sleep/Wake行认定本次已完成正常S3。
AppleIntelFramebufferDiags的SetState1确认延迟25000ms是本轮直接记录的延迟点，但未证明该模块独立根因。

20:05:52及20:06:32出现WindowServer WATCHDOG stackshot，bootSessionUUID均匹配测试前3AA9031F-328C-440E-90F7-2A308636D14C。报告为主线程40/80秒无响应，而非新内核panic。第二份表明watchdog尝试诱发崩溃后该进程仍未退出。
第一份主线程1014，TH_WAIT+TH_UNINT，图像UUID BA3AA1C0-FE6B-33B3-9D85-73F848394E3D偏移0x38022、0x15f92；已和本机TGL accelerator原文件UUID核对，符号分别为IGScheduler5::checkForProgress+0xa4及IGAccelEventMachine::eventTimeout+0x70。另有IOAcceleratorFamily2帧，但未取得匹配UUID的独立二进制，故未猜测其函数名。
checkForProgress反汇编显示等待并比较命令流进度计数。栈证明采样时该线程在进度检查等待路径，不证明某一条GPU指令或特定引擎就是原始根因。
其他Metal完成/释放队列等待主线程1014持有的内核mutex，与UI冻结一致；不能把它直接等同于早期hwSaveNVRAM保留槽panic。
新增20:08:33 gpuRestart在20:07:20强制恢复后的新启动内，不拿来解释本轮冻结。

结论：结果由“自动重启”变为“唤醒尝试后GUI冻结但系统部分存活”。hibernatemode0与结果变化有关，但本次S3完整周期未证实，不能宣称休眠镜像为唯一根因或睡眠已修复。
下一轮保留hibernatemode0测试条件，只比较native framebuffer路径，补齐2×2矩阵；S2驱动保持不变。不直接缩短/跳过GPU进度检查或重置引擎。
