# stopGraphicsEngine 的降电原因审查

这是对主代理新方向的只读实现建议，未改生产源码、EFI或电源。源为已通过普通启动的direct LRCA候选。既有 `stop-poweroff-guard-v1` 仅跳setPowerState(0)的V155恢复，曾完成离线构建但从未安装；其后续记录明确实际显示通知路径可能不同，不能沿用为新候选已获实机验证。

## 结论

若精确原生同步scope已证明调用目的为降电，应直接调用一次原生 stop 并原样返回，跳过整个自定义reset pre/post块。只抑制V155那一条写入虽然更少改文本，仍保留其他重置/禁powerdown/直接硬件动作，不能构成完整的降电契约。

普通reset、未识别原因的stop及其他GPU应完整保留现有pre→native once→post。Framebuffer DPMS逻辑无需改动。

## 现有自定义块的动作

| 段 | 动作 | 降电scope中的问题 |
| --- | --- | --- |
| applyPreStopEngineWorkarounds | RCS PSMI位12/7，其中名称含WAIT_FOR_EVENT_POWER_DOWN_DISABLE；GT clock/chicken/preemption WAs；错误清除/EMR覆盖 | 是重置准备策略，不能无证据当作降电必要准备。禁powerdown位尤其不应在降电目的下新写 |
| 同helper的V152 | BCS TAIL强行改到HEAD、CTL写0 | 软件强制丢尾/停止，可能绕过原生排空协议。保留普通reset分支即可，不应把它当作GPU idle证明 |
| V155 pre | 将非零RCS_CTL保存并OR启用位 | 为后续再启用设计；对降电没有对应需求 |
| V53/V161/V505 | 多次live MMIO和物理ring读、日志 | 降电路径的额外硬件访问和阻塞依赖，不属于原生stop契约 |
| V164 pre | 条件写GDRST并轮询 | 实际强制render reset，不只是诊断；不能在仅降电目的下默认执行 |
| V162 post | stop返回后写PERCTX寄存器 | 原生已停止/禁用之后的额外硬件访问 |
| V155 post | 写回保存RCS_CTL并强制bit0=1 | 明确把已停ring重新启用，是当前最直接的契约冲突 |
| V71 post / V160 | ERR清除、EMR覆盖、CSB读指针推进、live状态读 | 仍在原生stop之后干预engine状态，跳V155不足以移除这些动作 |

静态冲突不证明这些动作参与了已失败睡眠。原生 `setPowerState(0)` 在RVA 0x2aa6a直接call stop，返回RVA 0x2aa6f；IOService stop调用返回RVA 0x26463。真实显示WillSleep链是否同步走这个入口，以新native proof和运行计数为准。

## scope guard 最小契约

- key至少包含 `current_thread()` 和当前accelerator对象；不同GPU/无匹配线程不得贴原因。对象只在原生caller同步调用期间借用，不在scope外保存裸对象地址作生命周期证据。
- setPowerState只对state0建立降电scope；outerWillSleep只对明确的true分支建立scope。若参数不表示本次进入降电，保持普通路径。
- 嵌套scope必须按栈恢复，不能用单个全局bool。固定容量表溢出/异常匹配时应拒绝套用原因并计数；不能把另一个线程的scope当本线程。
- 不持guard内部锁横跨原生调用。RAII/显式配对确保所有正常返回都pop。异步派发到其他线程不继承这个原因；这是未覆盖，不应通过全局sleep标志扩大判定。
- `stopGraphicsEngine` 的原因判断必须发生在所有自定义寄存器读写、静态重置计数变更和日志之前。命中时只做软件计数、原生函数once、原样传递返回值；不得为了验证“关了没有”额外读live MMIO。
- 尽量不改变 `v155SavedRcsCtl` 等原普通reset状态。降电短路路径不修改它们，普通reset原文继续处理。

## 必要验证

1. 实际wrapper差分：普通/未知原因执行与当前wrapper完全相同的pre/post，降电执行零自定义硬件操作，native恰好一次，任意返回值保持不变。
2. 真实线程/嵌套：同线程同acc命中；同线程不同acc、不同线程同acc均不误判；内层scope返回恢复外层；并发scope和容量边界拒绝误用。
3. 精确native入口/参数分支/同步call与Lilu路由搬移前缀证明；不能将旧setPowerState直接caller验证替代新outer hook的ABI证明。
4. 原有BCS/UI/D13/AUX/光标/NVRAM、时序guard、direct LRCA，以及普通reset路径保留性。
5. 普通启动的计数只验证加载和已执行的分支。若powerdown counter为0，应记录此分支尚未实机执行，不能标成睡眠通过。

与v71硬件门相比，这个方向直接修复了一个可明确命名的reset-versus-powerdown协议混用；可优先形成独立候选，避免同时加入三worker所有权和未知PM join。
