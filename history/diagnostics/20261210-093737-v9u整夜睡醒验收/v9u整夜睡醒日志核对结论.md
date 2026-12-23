# v9u 整夜睡醒日志核对结论

核对时间：2026-12-10 上午，Asia/Shanghai。用户反馈整夜睡眠后正常唤醒、没有绿屏。本目录独立留存证据，不改写先前构建、基线和验收快照。

**结论：v9u 的实际加载身份、BCS 原生完成策略和正常睡醒链路通过本轮整夜验收。未观察到 BCS 提交等待超时、UI timeout、GPU 重置或人工补完成。夜间存在 CSB 保护拦截，已单独分析；不能把本轮写成“所有 CSB 记录均无异常”，也不能宣称原始绿屏根因已唯一确定。**

## 睡眠覆盖范围

系统记录 01:21:25 入睡，09:34:44 因 LID/Lid Open 最终唤醒，跨 **8 小时 13 分 19 秒**；中间有 **18 次 RTC/Maintenance DarkWake**，所以不是连续不间断的 8 小时深睡。最终 WakeTime 为 **0.657 秒**。精确时间线在 [sleep-wake-timeline.json](sleep-wake-timeline.json)，原件为 `pmset-log.txt`。

时间线解析已排除 `Wake Requests`，它们是计划请求，不是实际 Wake；本次实际记录为 19 个 Sleep 分段、18 个 DarkWake 和 1 次最终亮屏 Wake。

睡前/睡后 boot session 都为 `2CCFEED5-6899-4B39-8369-4F6571EEC6E3`，没有中途重启。kern.boottime 显示值与前次采集有约 1 秒差异，按一致的 boot session 识别同次开机，未据此误判为重启。

## 修复确实在运行

[runtime-after.json](runtime-after.json) 全项通过：

- 实际内核 UUID 为 v9u `4008234D-CBD0-3FCF-80CD-FE27B7BA89BE`。
- `asus-bcs-completion-policy=native-stamp-only`，`asus-bcs-orphan-retire-enabled=false`。BCS 人工补完成关闭；遗留 CCS 属性为 true 不代表 BCS 补完成也启用。
- ForceWake ACK、plane timeout 策略、LVPass/PS2Guard 身份和 mtl 4.4/HDR 4.2 哈希仍符合。
- 唤醒后快速体检 **PASS=53、WARN=0、FAIL=0**，见 [health-after-wake.txt](health-after-wake.txt)。脚本中一条 PASS 文案仍沿用旧 v9s 名称；实际调用本目录所引用的 v9u 校验脚本，以 UUID/属性 JSON 为准。

采集器 PID 610 仍运行，脚本内容逐字节匹配 v9u 归档。同次开机共有 23 份自动采集（开机、夜间维护及最终唤醒/后续时点），另有本轮手动只读采集 1 份。目录中还复制了早前 v9t 的同日样本，分析按 boot session 排除，未混入本轮计数。

## BCS0 提交与完成链路

全部 24 份同次开机快照均显示：

| 项目 | 结果 |
|---|---:|
| BCS switch 等待条件最终未满足次数 | 0 |
| BCS idle 等待条件最终未满足次数 | 0 |
| BCS 人工补完成阻止入口次数 | 0 |
| 首次 BCS fault trace frozen | 0 |
| UI timeout 已记录调用数 | 0 |
| orphan retiredTotal | 0 |
| GPU recoveryCount | 0 |
| ForceWake 最终 ACK 超时 | 0 |

因此，本轮不是靠 GPU 重置或人工推进 stamp 把画面恢复成正常。被修复的 BCS 超时人工完成判定入口没有触发；此次证明的是策略已关闭且正常提交/完成路径没有回归，**并非在硬件故障下实际触发了拒绝保护**。

保留窗口中持续出现 BCS stamp 发出和原生 CSB 转换记录。最终醒后约 6 秒 idx33 stamp 为 1732→1893，约 19 秒 idx32 为 22720→22851，约 49 秒 idx33 为 2370→2567；09:38 手动快照 idx32 为 40662→40789，idx35 为 138→165。各 idx 分别比较，不跨通道串接数值。使用 write-stamp 事件的 `c` 字段，`b` 是 ring tail。

这些是提交 stamp 与原生 CSB 活动证据，没有额外读取任意内核对象去声称逐个 returned stamp 已被直接验证。结合没有 timeout、没有恢复、显示实际交接和用户反馈，支持本次正常完成链运行良好；不等同于整夜所有 GPU 拷贝逐字节校验。

## 22 条 CSB 保护拦截的具体含义

按事件 sequence 去重，保留样本中观察到 **22 条 BCS 事件 1075，全部 tag=CSBX**。同一环形记录会出现在多份快照，不能把各快照次数简单累加当作新故障。未观察到 CSBY/CSBP/CSBS 标签。

对拦截前已有的 3072 上下文记录逐条对齐：

- **17 条**：active EL0 与 pending EL0 都无上下文，无法匹配通知中的 context ID。符合迟到/重复 A2I 通知的外观，guard 会拒绝向原生有效性断言传递；但仅凭这份日志不能确定它们最初为何产生。
- **5 条**：active EL0 空、pending context ID 与通知匹配，满足现有 `xeCsbResync` 的重同步谓词。它们不能一概归为“纯重复”。当前 trace 没有单独记录原生 I2A 重同步调用，因此这是条件匹配证据，不把 5 条直接写成独立观测到的 5 次成功重同步。

22 条后续保留窗口都还有新的提交，未出现 timeout、永久冻结或人工补完成。某些下一次提交间隔跨维护休眠可达数秒，不能直接当作 GPU 执行延迟。guard 拦截并不自动等于提交丢失；本轮没有充分证据修改 CSB 重同步或强制放行被拦截的通知。

逐条记录与分类见 [csb-guard-unique.json](csb-guard-unique.json)、[csb-guard-classification.json](csb-guard-classification.json)，快照统计见 [bcs-analysis.json](bcs-analysis.json)。这是后续复发时值得与首 timeout 对齐的具体观察点。

## ForceWake 与显示交接

睡前 01:14:12 到本轮 09:38:08 的快照中，FWACK reused 从 428 到 1952（+1524），pending 观察从 14 到 218（+204），最终超时仍为 0。pending 是累计发现复用域 ACK 未就绪的次数，不是当前挂起数；区间包含入睡前和最终唤醒后的活动，不能把增量全部归于维护 DarkWake。

最终显示 trace 中：

1. 恢复期 control `0x82000400`，pending surface=0，旧 surface `0x47ff4000`，兼容校验事件 616=1。
2. 从事件 664 开始屏蔽，到事件 666 reason=1，间隔 **470.458 ms**。
3. 原生新 surface `0x4db25000` 到达，control 读回 `0x84000408`；后续 frame count 70749→70762。

这次走原生新画面释放路径，没有 reason=2/3，`xe-plane-timeout-deferred=0`。此前 5 秒异常显示保护的实机触发仍未覆盖。

## 统一日志与边界

01:11:30 至本轮查询时，目标条件检索只返回两条开机 `MultiForceWake Enabled` 信息，没有 waitForStamp、restart_channel、GPU restart/panic/hang 或 stamp_idx 故障记录。该信息是正常启用提示，不能误计为 ACK 故障。见 `kernel-fault-search.txt`。标准诊断报告目录未发现本次开机后的 GPU、panic 或 WindowServer 报告，见 `new-gpu-reports.json`。日志结论仅覆盖系统实际保留的记录；环形 trace 不构成整夜连续全量历史。

另有独立的待机现象：pmset 电池读数从入睡 100% 到最终唤醒 53%，且有 18 次维护 DarkWake。这个变化值得单独查待机耗电和电量读数，**本次 GPU 链路通过不能算待机功耗也通过**。尚未核对电池计量、整夜 PC8 或各维护任务耗电，不能直接归因于 v9u；本轮未调整电源参数或关闭维护任务。

## 当前验收结论

可将 v9u 记为“实际加载 + 一轮含 18 次维护 DarkWake 的整夜正常睡醒通过”，保留现版本与采集器继续日常观察。本轮未发现足够证据支持新的调度功能改动，没有重新部署驱动、主动制造故障或发起电源操作。

仍未完成的证明：最初丢提交的唯一根因、BCS 异常阻止分支的实机触发、显示超时分支的实机触发、所有未来睡醒均不会绿屏。现有回退材料保持不变，不用这一轮成功覆盖这些边界。
