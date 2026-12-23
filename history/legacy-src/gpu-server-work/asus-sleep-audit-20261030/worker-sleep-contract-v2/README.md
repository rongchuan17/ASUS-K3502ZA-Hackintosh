# 不重启条件下的睡眠协调修正

这是离线源码修正和本机原生代码核对，不是已接入GPU驱动的修复包。没有kext、EFI配置、安装器、IOKit通知注册、MMIO/RTC/NVRAM访问或电源动作。不能把主机模型通过写成真实睡眠成功，也不把已撤回S4重新包装试机。

用户最新要求暂不重启。此前已授权的时序除零防护已安装并核验到UMaster，只有NG可执行文件和config变化，救援原文件已验证；当前实际仍运行B19…启动的784原NG，新磁盘B366…候选尚未加载。该状态分别记录在fb-timing-divguard-v1安装回执和user-no-restart-runtime.json。

## 本轮具体完成的代码

WorkerSleepContract.hpp 重写为一个64位原子状态，统一包含准入、在途计数、周期、阶段及恢复位，修正旧模型的过早就绪接受和取消恢复缺口：

- 准入与在途计数一次CAS完成；关闭后拒绝新的任务，已获得许可的任务可退出，计数未归零不确认排空，不按超时强行重开。
- 许可只能移动、不能复制，释放后不能重复减计数；计数和阶段位分离。
- SleepTicket 与 WakeTicket 类型不同；只有进入本次恢复阶段才能取得有效WakeTicket。前一周期就绪事件、其他协调器的票据均拒绝，不允许跨显示/GT域误用。
- 引擎就绪、显示就绪及恢复返回三项均满足才重开。仅收到开始唤醒或仅有旧engine事件不重开；整个状态转移在同一原子字中完成。
- 取消睡眠具有独立入口，必须由未来接入者证明同一周期没有失电；有在途任务时继续保持关闭，排空后才恢复。不能把泛用WillNotSleep消息直接当成这个证明。
- 周期耗尽时保持关闭，不回绕重用旧票据；协调器本身不能复制，须与所有回调具有明确生命周期。

这些是条件明确的协议改进。参数中的“verified”只是未来接入者应提供的证明，不是模型自己验证过硬件。没有暗中把它绑定到当前内核或旧S4的入口Hook。

## 测试

test-contract.cpp 覆盖旧周期/过早就绪、不同实例票据、带在途任务的取消、移动许可/重复释放拒绝，以及4线程下200轮关闭—排空—恢复/取消。每轮先确保存在新的任务活动，再进行关闭；仅“没有任务时关闭”不算并发覆盖。

ASan/UBSan和TSan两种构建分别通过，输出在asan-result.txt及tsan-result.txt。测试中的“hardware-access stand-ins”仅是主机内存中的活动计数，不是GPU访问。另以MacKernelSDK按内核编译选项生成对象，检查64位原子无锁及代码可编译；对象没有kmod入口，不能安装。

## 实际异步任务覆盖核对

inventory.json及fragments保留14个具名回调的原源码与哈希；这是直接调用清单，不是完整可达性证明。尤其不能只处理旧S4的两个任务：

| 任务 | 已读到的行为 | 当前参数下的取舍 |
|---|---|---|
| v71EmrEnforcer | 50ms永久任务；EMR/ERROR读取早于mmioValid，另有必要的GGTT保护 | 不能永久关闭或删掉GGTT保护；只有映射有效也不代表电源域就绪 |
| xeFwIdleWorker | 100ms周期；通过xeEngIdle读取硬件，持Apple FW锁后释放forcewake | NoDrop单项已失败，不能把它当整个生命周期协调 |
| xeRetryWorker | 按需ForceWake、最多名义200ms轮询及重试写 | 需纳入取消/退出，不仅取消pending timer；并非证明失败时正运行 |
| fbTimingsWorker | 原生时序读取，50ms、最多5分钟 | 已有真实启动除零栈；新增除零防护不等于PM安全 |
| xeAuxBlApply | 经原生AUX函数读写背光 | 当前AUX亮度参数启用；需显示域准入，不能破坏日常亮度 |
| v54IrqWatchdog | spoof路径启动初期2秒间隔、最多5次IRQ读写 | 不是永久任务；不能把早期存在当成12分钟后仍运行 |
| V60/V45诊断 | 含硬件/子设备操作，但由isV60MonitorEnabled门控 | 当前无-ngreenexp/-ngreenv60，按源逻辑不执行，不能用未启用分支解释本轮 |
| xeCsStateWorker/发布回调 | 多数直接读软件状态或IORegistry，部分还有间接可达调用 | 不把全部日志任务统称硬件写入；需继续逐条可达性核对 |
| 启动背光hold匿名回调 | 超时调用xeBootHoldRelease写显示寄存器 | 只在相应启动hold状态有作用，需单独处理生命周期 |
| xpApply | 可改CPU/PCI电源配置 | 当前缺少-ngreenpm，安装入口提前返回；未批量开启此功能 |

## 原生通知与仍未完成的接入条件

读取了已归档Apple公开源码及当前SDK。归档主分支不是本机25.6.0的逐字源码，因此另从精确内核UUID1291…的KC分析视图提取native目录：priority通知状态设置、后续驱动通知方法、priority注册和ack包装均有实际字节可核对。这些视图和汇编仅供分析，未安装。

公开参考中的priority通知先于该根域状态机的interested-driver通知；本机方法中也能看到阶段切换和相应虚槽。但这还没有证明独立IOGraphics显示通知链、完整子设备降电及所有worker都遵循同一个时序。

SDK明确SystemWillPowerOn时多数设备仍不可用；不能以这个消息直接恢复MMIO。WillNotSleep文档跟在CanSystemSleep后，参考systemDidNotSleep也说明内核通知后的取消限制；不能假设每次will都有固定配对的取消/恢复消息。

参考IOServicePM的超时处理会把未回复视为允许继续，因此“给PM一个等待时间、永远不ack就能保住硬件”不成立。旧外层IOGraphicsAccelerator2还会持accelerator+0x88锁；若worker会等待它，在那个入口直接同步排空仍可能成环。映射指针、全零/全FF寄存器及函数名字都不是恢复就绪证明。

实际接入还必须补齐：早于真实降电且不会过早撤掉GGTT保护的入口；每个任务完整依赖和可退出界限；取消/超时后的系统继续行为；显示与GT域分别何时可访问；实际engine-ready来源及同周期证据；pending/running timer单一所有者与生命周期。尚未证明这些条件，不导出新的可安装门控，也没有追加写入当前EFI或安排睡眠。当前继续尊重暂不重启要求。
