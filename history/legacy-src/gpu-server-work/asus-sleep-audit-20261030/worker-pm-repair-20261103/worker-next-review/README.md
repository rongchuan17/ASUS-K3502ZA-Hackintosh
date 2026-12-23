# 自定义 worker 的下一轮 PM 准入审查

范围：只读源码与本地精确反汇编，未操作目标机、EFI或电源。direct LRCA 候选的实机结果由主代理取证，本报告不将其视为 GPU idle/PM 同步证据。

## 可直接落地的首个绑定

可以先只把 v71 的有限 MMIO 内容接到一个永久存活的硬件访问门。它不需要等待完整 thread-call，也不依赖 `PeriodicThreadCall::finishPause()`。

1. 在正常初始化阶段取得并保存 BAR0 裸地址、长度、dummyPhys 和期望PTE；映射、getLength虚调、retain、bootarg解析均在门外完成。配置路径也必须与关闭在同一门上串行；关闭以后不得由迟到初始化重新打开。
2. IRQ-disabled `IOSimpleLock` 内只做 open/epoch 判断、已验证范围内的直接 MMIO 读写与原 V116 TLB flush，生成一个栈上结果。不得在门内调用 readReg32/writeReg32（含虚调/INDEX fallback）、native函数、logger、分配器或OSObject引用操作。
3. tick 退出门后再做日志或其他CPU收尾。关闭门仅获取同一短锁、清 open、推进不复用代号、解锁。这一步返回后，上一次硬件段已经退出，迟到tick只能跳过；旧tick后续CPU日志无需阻塞PM。
4. 可以先保留当前实机候选的原v71排程，让closed期间的tick只做CPU续挂。这样首轮实际PM绑定不必同时引入未实机的三timer所有权迁移。若使用owned timer，PM首绑定仍只闭硬件门，不调用阻塞cancel_wait。
5. 同线程重入通过“门内不调用任何会回调的代码”和关中断避免；不同线程关闭等待的只是固定长度硬件段。门的lock不在本阶段释放。后续终止路径需先闭门，再在已证明无依赖锁的线程中取消/释放完整timer。

这能交付真实的“v71停止访问硬件”边界。它不证明 native PTE writer 或GPU停止，也不封住其他worker。因此关闭的**语义时点**仍须由精确原生入口证明：若关闭过早，native还可能改写GGTT[0]，GPU仍可能取VA0；不能只因门可安全实现就认为整个睡眠已安全。唤醒重开还需同代号的硬件准备条件；普通DidWake名字或映射非空不够。

## 三个当前body的依赖

| body | 实际依赖 | 能否直接整body放短门/从outer同步join |
| --- | --- | --- |
| v71EmrEnforcer | readReg32 → IOMemoryMap::getLength虚调；MMIO；首次bootarg检查；条件SYSLOG；V116写PTE和TLB flush | 不能原样放门。抽出有限直MMIO段后可闭门；完整body等待仍包含日志/虚调依赖 |
| xeFwIdleWorker | native `*(*(accel+0x1468))` IOSimpleLock → gFwLock；forceWake可能分配gFwLock；ACK轮询与fallback多次读写；最后IORegistry setProperty | 不能原样放门；不能持门阻塞native锁或等ACK；outer尚未证明没有这些caller-held依赖 |
| fbTimingsWorker | serviceMatching/getMatchingServices迭代；原生hwCRTC函数；内核分配；setProperty与native对象字段 | 无法原样短门。若已Ended，完整body已返回，finishPause只等thread-call epilogue；Running时不能凭outer在+88之前就同步join |

FW idle 若要后续降依赖，可用“门 → TryLock(native AppleFW) → TryLock(gFwLock)”，任一失败立刻跳过本tick。内部必须只固定counter和直MMIO，不能再调用xeForceWakePub，否则会二次锁gFwLock及执行ACK/fallback。ACK需专门可取消协议，每次硬件触碰在门内短事务，关闭后不再fallback写。不要简单删ACK并称语义不变；本轮不建议将该改造随v71门一同装机。

## PeriodicThreadCall 的集成约束

`initialize/resume/beginPause/finishPause/shutdown/snapshot` 需要同一个串行lifecycle所有者。当前类不是可从任意PM通知线程并发调用的组协调器。

- `resume` 在锁外检查 Paused；`beginPause` 对 Paused 的成功快速返回也在锁外。并发resume与beginPause可错过关闭。
- `snapshot` 先检查New/Stopped再取lock；与shutdown并行会遇到被释放的lock。因此新sysctl应读永久门lock中的状态/原子计数，不能无保护地snapshot可能被shutdown的timer。
- 组关闭顺序必须先对全部已存在producer执行beginPause，再finishPause全部；不能边关一个边等待一个。Ended也要finishPause等待完整runtime epilogue；不能把零body计数当作可释放call。
- New表示尚未初始化，不代表以后不会初始化。PM关闭与三处启动初始化必须共用全局准入；迟到初始化只能保留Paused，不得在降电后resume。
- 重复WillSleep应幂等关闭，重复DidWake不能重开已Ended任务。取消睡眠、唤醒、stop必须有同一代号，不可由任何一个迟到DidWake把后一次关闭恢复。
- 回调自己调用finishPause必须拒绝，不能随后继续原生降电。失败不能当成“已排空”。
- 持组mutex横跨native WillSleep/DidWake也可能产生重入/跨线程锁环；仅加一把mutex不能自动满足串行契约。v71硬件门的最小方案能避开这一组生命周期问题。

## 应验证的并发性质

无需重跑与实现同构的happy-path测试。新硬件门有实际代码后，至少检查这些可证伪性质：

1. 人为卡住旧tick的门内payload，另一线程close必须等待该payload最后一次写；close返回后再送迟到tick，硬件替身计数不再变化。
2. 卡住旧tick门外的logger/分配替身，close仍能返回；证明没有把完整body隐性join进PM。
3. pre-capture BAR元数据后关闭再执行旧tick，禁止解引用已毒化的BAR/PTE地址；校验必须位于第一次硬件读之前。
4. close与迟到初始化/重配交错，不允许重新开放；错误代号/重复wake不得开放新一轮关闭的门。
5. MMIO边界最小长度、未配置/配置失败、dummyPhys缺失都应拒绝访问；保持原V116 payload语义对比，不以新gate预期值替代原实现做断言。
6. 使用IRQ-safe锁的kernel编译产物中，门内调用图不含logger、OSObject retain/release、映射、native虚调、ACK轮询或INDEX2 fallback。宿主sanitizer不能证明这一项，应结合目标对象反汇编检查。

本报告只提出上述待实现测试，没有宣称它们已经执行。既有13场景/300循环只覆盖原owner类，不覆盖新的实际PM硬件门。
