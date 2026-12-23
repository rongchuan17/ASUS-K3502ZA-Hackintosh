# v71 纯硬件段准入门：隔离开发产物

本目录克隆已通过本机普通启动的 direct LRCA 项目，没有导入三 worker 的 owned-timers 改造。只增加v71 payload门与tick分段；**未绑定任何真实PM入口，未安装，也不具备睡眠测试资格。**

2026-11-03 后续工程修复：原 `candidate-build/log.json` 保留第一次私有成员访问编译失败；修改前文件保存于 `pre-private-access-fix-20261103/`。现改由现有 friend `Gen11::start` 在锁外准备 BAR/length，free adapter 不访问 NGreen 私有成员，不把映射可用当作硬件上电证明。完整构建 `candidate-build-privatefix-20261103` 已通过：UUID `B336D6F1-5261-355A-8822-77DCD7474428`、SHA256 `2a008da6442963009603defa3b3e71b534e1fcbc6532c61ea32f72a67b56ea1f`；273 条告警与 direct 基线相同，无新增或删除导入，strict 签名通过。原 payload、低位条件、timer 尾段和其余原文件保留，ASan/UBSan、TSan 既有场景重跑通过。见 `privatefix-verification.json`；这只消除编译阻碍，仍不可安装。

实现入口：`V71HardwareGate.hpp`、`V71HardwareGateRuntime.inc`、`prepare_gate.py`。opt-in 参数为 `-ngreenasusv71gate`，缺少参数时原payload原文执行。

门内只使用预备的BAR0裸地址和长度，直接读取原来三个诊断寄存器；dummyPhys非零时，保持原V116的low-only比较、LO→HI→TLB flush的写值和顺序。没有重新启用已被原代码移除的EMR写/ERROR清除，也没有激活注释中的V80 plane操作。需要完整范围至少0x800008字节；配置同时校验指针对齐、非空和uintptr溢出。

映射/getLength虚调、bootarg解析、日志、对象引用和原timer分配/50ms续挂全部在锁外。kernel adapter锁为IRQ-disabled IOSimpleLock，读写函数只有直接volatile BAR访问。关闭门只等待正在执行的有限硬件段，不等待门外日志、IORegistry、分配或完整thread-call epilogue。

ticket携带代号。每次close退休前一代，包括重复close；迟到tick、旧wake authority和关闭后的普通启动configure不能恢复准入。重开只能显式调用 `openAfterClose` 并提供最新close authority及新预备的window。此API只验证软件代号，**调用者仍需先证明同一轮硬件已就绪**；当前没有任何PM调用者使用它。代号到UINT64_MAX时永久封闭，不回绕。

门和lock是固定存活对象，本阶段没有释放接口，因此只读sysctl快照不会与锁销毁竞争。只读 `debug.ngreen_asus_v71_gate` 为v1、96字节，描述软件状态/计数，不能当作硬件已上电或睡眠成功证明。

`test-gate.cpp` 使用生产header和宿主BAR/锁替身：实际GPU、原生驱动代码和内核均未执行。差分oracle从精确原始v71源码提取，比较完整有序读写轨迹和最终寄存器，而非由新gate公式构造预期。包括high-only不一致仍不修的原规则。

已运行 ASan/UBSan 与 TSan，各7组场景、3000组原规则差分及200轮并发关闭/重开。测试覆盖门内旧payload阻塞关闭、门外logger不阻塞关闭、PROT_NONE地址上的旧ticket不触碰硬件、迟到配置/重复close/旧wake拒绝及并发tick。结果见 `asan-result.json` / `tsan-result.json`。这些测试不能证明PM入口选择、实际MMIO时序、native PTE竞争或GPU idle。

`verify_sources.py` 反向撤销精确新增包络后验证原cpp逐字节相同，验证原timer尾部及其他全部direct源码文件未变、kernel adapter只有直BAR读写。`build.py candidate` 执行固定SDK/Lilu依赖的完整构建并保存编译前/后/签名后源码hash；`candidate-build` 仍只是未安装开发构建。

后续由主代理接入精确PM hook。仍需处理：关闭过早后native/GPU仍可能需要GGTT0安全页；首次原生提交前的恢复时点；FW idle/native锁及ACK等待；FBT启动任务；同步AUX/显示/诊断旁路；最终终止取消与映射释放。本门只对v71段给出可验证硬件闭门边界，不宣称覆盖整机睡眠。

复核新增构建：`python3 verify_sources.py`、`python3 verify_privatefix_build.py`。重建必须选择未存在的新目录，例如 `python3 build.py candidate --output-name candidate-build-privatefix-repeat`，不得覆盖历史失败或已验证输出。更晚 native WillSleep 返回点的屏障审查见 `../next-workers-review-20261103/README.md`；目前仍未证明安全关闭 V71 的完整硬件条件。
