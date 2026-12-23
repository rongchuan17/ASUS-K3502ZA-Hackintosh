# Awake FW watchdog cutoff 独立审查

当前精确候选未见剩余源码/操作器阻塞，可以进入普通启动资格验证；完整睡眠仍未获得资格。原xeFwIdleWorker和核心ForceWake保持原文，没有PM hook或ACK/fallback修改。

新owner独占100ms续挂，初次仍5000ms；原gFwIdleTc保持null，使原body尾部续挂失效。60秒cutoff在独立thread-call上下文运行，仅持新ownerLock，原body不拿该锁。它先切断续挂，在timer锁外cancel_wait完整等待body/epilogue，然后验证Paused、无body、dispatch==completed才发布phase3。

资格阶段不销毁锁、call或context retain，状态读取不与shutdown/free并发。正常关闭后重复start不会重开。已修复失败重试覆盖qualifier句柄的问题：phase4后禁止重试，新增宿主断言也覆盖此情形。

操作器的context、atomic、restore、main AST与上一轮独立审查并经过9组故障注入的direct控制器完全一致。新runtime以预安装的已加载direct UUID/args与磁盘B366基线分别核验；候选资格检查80字节ABI、phase3/errors0/Paused/noBody、dispatch>0且等于completed、60秒elapsed和两次计数冻结。条件direct repair未触发只单独记录，不假称实机执行。

打包器核对最终构建源码hash、宿主测试源码hash、两文件范围、原配置语义及混合bundle strict签名。控制器没有睡眠、重启、熄屏或风扇动作。

可进一步收紧资格表述：对两次快照都检查phase3，并把pmset stats放到第二次快照之后；当前只强制第二次关闭，但最终关闭状态和计数冻结仍被验证。这些不增加物理写入风险。

60秒截止排程本身不证明一直清醒。这里只排除这一个自主watchdog之后的CPU活动，不证明GPU idle、核心ForceWake停止、原生PM已修复或完整睡眠成功。源码与控制器hash、事务AST对比结果见review.json。

没有操作目标机、EFI或电源。
