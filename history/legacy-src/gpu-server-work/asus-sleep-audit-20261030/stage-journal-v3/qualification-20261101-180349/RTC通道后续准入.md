# RAM故障留存未通过后的下一通道准入

2026-11-01，Asia/Shanghai。仅重新审查保存的本机精确KC及本轮日志，没有构建、安装或授权新实机候选。

## 本轮带来的改变

故障自动重启后，RAM页没有身份头或任何本轮完整标识；原生RTC仍留下1F。下一方案应先处理“输出能否留存”，不能只增加更多RAM事件。1F仍不证明rtcRecordTracePoint已返回，也不证明最终callback state为3；原生恢复跳过内层返回帧的限制依然存在。

## 精确接口的新限制

本机 AppleRTC UUID0774141D…，分析视图 capture-channel-audit/late-stage-20261031/AppleRTC-KC-view.macho；仅分析，不安装。

rtcRecordTracePoint(this,a,b,phase) 在0xffffff8001c20f52测试phase。phase非0时走1c20f7b..1c20f97：只将phase低8位交给rtcWrite(0xB7)，随后跳过两个32位字段的写入。**不能简单在既有phase=0x1F调用中修改a/b来附带case标记；这些参数在该分支不用于写这两个字段。**

phase=0分支才会分别用b写B0..B3、用a写B4..B7，见1c20fb8..1c21098。这会改原生完整8字节记录，B0..B7并不是可直接占用的空闲区域；不得以某一轮上位字段为0就认定其无所有者。后续原生PMTrace也可覆盖它。

此函数在1c20ef1调用ml_set_interrupts_enabled、1c20efc调用IOSimpleLockLock；在1c2117d解锁、1c21185恢复中断状态，之后还可能调用updateChecksum。相关本机kernel符号分别为0xffffff80004cd010、0xffffff80004ca860、0xffffff80004ca920。B7写入完成不等于整个函数已解锁返回。新增调用还可能遍历校验范围并增加额外I/O和锁依赖；现有DisableRtcChecksum不能把这些额外行为全部消除。

## 新候选必须回答的问题

1. 若审查“原生RTC完整返回之后留下一个独立短标记”，需要证明调用点已脱离RTC锁、对象寿命有效、同CPU/单次门槛明确，以及原调用恰好一次。不得在AcpiHwWrite等更深层锁上下文直接套用这项资格。缺少标记仍不能判定原生调用没有返回。
2. 必须明确如何保留原故障阶段和原生detail语义、如何绑定新case/boot/generation、如何识别撕裂/旧标记，以及接下来的原生phase覆盖会使哪些结果不可判读。不能把短CRC当作认证或原子提交。
3. 先做纯离线格式/错误路径核对，再准备不睡眠的可回退通道资格候选。未经对应授权不写RTC、不改PMTrace、不改NVRAM；不能用本轮的旧睡眠授权验证新方案。
4. 若上述所有权或晚期锁准入无法满足，停止该方案，转向独立外部通道的可达性核验，或有效无加速对照设计。DBG2的0x3F8不是实物UART可用证明；不凭声明接线或购买器材。有效无加速对照必须先证明不会再被IONDRVFramebuffer阻止睡眠，不通过强制忽略阻止条件伪造对照。

这些是设计准入条件，尚不是可安装补丁或根因结论。原有BCS/UI/D13TC2/GGTT/NVRAM修复继续保留。

## 上游复核

2026-11-01重新读取的[本机上游issue](https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe/issues/4)仍可见作者10月30日回复：XPS系统睡眠未解决，建议先有效无加速对照。该回复不提供本机新根因，也不能替代本机实际scheduler5、1F写入/返回和故障留存证据。未向上游发送消息。
