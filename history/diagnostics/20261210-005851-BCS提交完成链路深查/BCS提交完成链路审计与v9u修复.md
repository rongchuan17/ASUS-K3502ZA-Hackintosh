# BCS0 提交/完成链路深查与 v9u 修复

2026-12-10，Asia/Shanghai。本轮以实际加载且通过一次 672 秒 Deep Idle 唤醒的 v9t 为起点；不改写旧快照、v17 基线或旧验收记录。

**明确修复一处完成语义缺陷：BCS0 超时兜底把“已无活跃槽位”推断为“可以人工报告提交完成”。v9u 停止对 BCS 索引 32..35 人工补完成，保留真正的原生完成链。另补充提交等待超时诊断，未修改队列推进、等待上限或提交重试。绿屏的最初丢提交根因仍不能据此宣布全部解决。**

## 本机精确原生驱动对照

从本机 `/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics` 读取身份及反汇编，保存 18 个有关函数；原始二进制未改动。散列与 UUID 在 [donor-identity.json](donor-identity.json)，调度与完成函数的独立 `.asm` 文件位于本目录。此前同版本审计位置也已通过 `05-文件索引/所有文件清单.tsv` 查询确认。

链路逐项核对：

| 阶段 | 原生代码与判断 |
|---|---|
| writeStamp / submitToRing | 提交时记录 stamp 和 CPU ring tail。函数返回不是硬件已接受或已完成的证明。 |
| evalWaitQueue / evalWorkQueues | 使用 current/pending bank 及工作位图选择上下文；updateRingTail 写上下文映像。正常样本只有 pending EL0 的 key 0/0x100，没有 EL1 记录，不能据此证明所有未来路径都不会出现双槽。 |
| prepareExecListAndSubmit | 0x3ba26 等处改变上下文引用计数，再调用 submitExecList；输入含调用栈计数数组。不能在等待超时后直接返回、缓存原始参数异步重试，或重复调用原函数：这需要完整队列所有权和引用撤销证明。 |
| CSB conversion / handlers | 保留原始 CSB 转换、guard 与既有 A2I resync。前轮正常睡醒窗口未见 guard reject；部分原生状态位有重排/调度含义，不能把它们直接当作 GPU 错误并丢弃。 |
| signalDisplayStampUpdate | 精确原生 0x2ad78 是 `movl %r14d,(%rax,%rcx)`，直接向 task stamps 对应槽写入传入值，随后 sfence、通知调度/事件机；其中没有重新执行丢失的 blit。 |

## 明确缺陷：空槽位不能证明拷贝已经完成

原 `ASUSUiTimeoutDiag::evaluateCcsOrphan` 对 BCS 索引 32..35 也适用。满足无活跃上下文、四槽为空、原生 progress=false、returned 不变、submitted-returned 在 1..32、三轮命中等条件后，返回 `outStamp=after.submitted`。`timeout()` 随后释放诊断 owner，再调用原生 `signalDisplayStampUpdate(accel,index,submitted)`。

这产生两个可以从实际判定函数和精确原生写入语义构造的反例：

1. **未执行的拷贝被报告完成。** 提交丢失后槽位为空，returned=100、submitted=101；目的数据仍旧。旧函数第三轮允许人工写 101，完成依赖被放行，但没有代码把目的数据补拷贝。空槽位无法区分“已完成但通知丢失”和“从未执行”。
2. **与新的真实进展竞争，写回旧 stamp。** 旧函数决定写 101 后、真正调用 signal 之前，GPU 若已推进到 105，原生函数的无条件 32 位 store 仍可写回 101。诊断 owner 只串行化这段诊断，不是 GPU 完成内存的锁。这个反例证明缺少并发正确性保障，不代表已经观察到某次实际回退。

反例使用从 v9t/v9u 原文件提取的 `evaluateCcsOrphan`，不是重新手写一个近似谓词。对目的数据和原生 store 的模拟仅用于展示缺少执行证据的后果，**不是本轮在实机制造丢提交、GPU 竞争或绿屏的复现**。见 [test-bcs-completion-asan.txt](test-bcs-completion-asan.txt)、[completion-test-extraction.json](completion-test-extraction.json) 和 [native-completion-store-evidence.txt](native-completion-store-evidence.txt)。

此前为了打破永久等待，启用了这一已有兜底，旧记录也明确它不等于重新拷贝。本轮进一步核清下游可见的原生 store 和竞争窗口后，收紧 BCS 完成语义。历史 20:17 绿屏时该兜底尚未启用，且上一轮正常唤醒 retiredTotal=0，所以它**不能解释最早的绿屏故障**，但确实是目前完成链里的潜在数据正确性缺陷。

## v9u 的改动与边界

- 对 BCS 索引 32..35，`evaluateCcsOrphan` 始终拒绝人工补完成，清零该索引 streak；不篡改 submitted/returned、不提交替代 blit、不丢弃正常完成通知。
- 保留 timeout/progress/active 诊断、首次 BCS timeout 现场冻结、ForceWake ACK 修复及唤醒 plane 修复。
- 根属性 `asus-bcs-completion-policy=native-stamp-only`、`asus-bcs-orphan-retire-enabled=false` 明确区分 BCS 策略；旧 `asus-ccs-orphan-enabled` 继续仅表示遗留 CCS 功能状态，不能再把它理解为 BCS 补完成也启用。
- CCS 索引 24..31 的遗留恢复保持原样，测试只是确认本次未改变它，**不构成对 CCS 人工完成安全性的认可**。本轮没有其故障现场及独立迁移验收；其相似语义风险仍须后续专项评估。
- 代价明确：如果 BCS 后续真的丢提交，等待可能继续，画面仍可能停住；本修复防止把未完成数据错误报告为成功，不能代替找到最初丢提交原因。

## 剩余提交窗口：增加证据，不盲改调度

`xePrepSubmit` 的 switch-bit 与 idle 等待达到上限后仍会调用原生提交。已有正常样本未出现 switch 等待达到 2 ms 的记录，也没有证明该窗口就是当前绿屏根因。因此没有新增长自旋、强制 LOAD、跳过提交、GPU reset 或额外 ForceWake 常驻。

利用原来已经读取的最终寄存器值，新增：

| 诊断 | 含义 |
|---|---|
| `xe-bcs-switch-wait-timeouts` / 事件 4506 | switch 等待结束后 bit30 仍未清除 |
| `xe-bcs-idle-wait-timeouts` / 事件 4507 | idle 等待结束后，既有等待条件仍未满足 |
| `xe-bcs-synthetic-retire-blocked` | BCS timeout 进入被禁用的人工完成判定入口的次数；每次入口累计，不是实际完成数，也不是唯一故障数 |

最后一次轮询恰好在上限转为就绪时，新计数不误报超时。寄存器不可读的全 1 也会保留为未满足状态，结合 trace 原值分析，不能只凭计数断言硬件一直忙。旧聚合 gIdlwTimeout 的历史计数语义未改动，不应替代这些 BCS 专用诊断。

本次未增加寄存器地址或硬件访问，没有新 hook；属性由已有每秒诊断 worker 发布，trace ABI 不变。单独新增事件可在首次故障冻结窗口内与提交/CSB 对齐。

## 离线验证与构建

- 实际完成谓词提取测试经 ASan/UBSan 通过：BCS 四索引、旧 outstanding 1..32 的全部范围、输出参数未被虚构填充、两种反例、八个 CCS 索引原行为和负条件、计数器。
- 实际 `xePrepSubmit` 旧/新函数提取对照经 ASan/UBSan 通过 6 个场景：正常空闲、switch 超时、idle 超时、两种最后一轮就绪边界、不可读 MMIO。原生调用次数、返回值、ForceWake acquire/release 次数和总延时相同，见 [test-bcs-submit-asan.txt](test-bcs-submit-asan.txt)。这些是受控主机模型测试，不是硬件提交压力测试。
- 47 个源码文件中仅修改 `kern_gen11.cpp`、`ASUSUiTimeoutDiag.hpp`、`ASUSUiTimeoutInstall.hpp`。编译前、实际编译及编译后源码清单相同；完整签名验证通过。ForceWake 与 plane 修复函数体保持 v9t 原样。见 [v9u-from-v9t.diff](v9u-from-v9t.diff)、[source-review.json](source-review.json)。
- 部署夹具验证完整 kext 暂存/读取、精确配置切换、幂等、拒绝外部漂移、写后校验失败恢复原配置，以及 v9t 完整回退副本，见 [test-deployment.txt](test-deployment.txt)。

| 身份 | v9u 预期 |
|---|---|
| 包 | `NootedGreenK3502ZABcsCompletionV9u.kext` |
| UUID | `4008234D-CBD0-3FCF-80CD-FE27B7BA89BE` |
| 二进制 SHA-256 | `e3941e89c6782c5863628d7fc95f99306ce243be59c96532d6d338f67cd8ca40` |
| 配置 SHA-256 | `a84fa34d831545390c5a86bd7b0db28bf308a5899b5d958944cc4d60a8faa25f` |
| build 属性 | `v9u-native-bcs-completion` |

## 部署与下一步验收

01:07 已写入按 GPT UUID `9C84351A-3C37-40DE-897C-8AA97861A58B` 验证的内置 EFI，36 项启用 kext、21 项启动参数不变，配置语义仅切换 NootedGreen BundlePath。部署回执为 `apply-20261210-010709-805921.json`。独立重新挂载回读已通过：配置、完整新 kext、EFI 旧配置/旧 v9t、独立回退包均匹配，随后已卸载。见 `installed-efi-with-local-rollback-verification.json`。采集器脚本更新也已完成，原文件备份及两版散列见 `collector-update.json`；当前进程未重启。

直接回退为已通过一次睡醒测试的 v9t：本目录 `rollback-v9t.kext`、`config.before.plist`，EFI `config.rollback-v9t-20261210.plist` 均保留。`deploy.py rollback` 会校验身份后精确回退；原 v9r/v9s/v17 材料也未删除。

只读采集器升级已校验现有脚本确为已知 v9r 版本，备份为 `collector.before.py`，再原子替换同路径脚本，补充保存 ForceWake/plane/BCS 计数和新事件名。LaunchAgent 配置、当前进程和轮询周期不变，下次登录加载新脚本；不会因此触发电源动作。

部署后再次只读核验，当前内核运行态仍是 v9t，recoveryCount=0、首故障 trace 未冻结；见 `runtime-v9t-after-staging.json` 和本目录 `captures/`。本轮开始时 `runtime-before.json` 全项通过，recoveryCount=0。新构建尚未做实机加载与睡醒验收，不能把离线测试或 EFI 写入说成运行态修复已生效。

请保存工作后正常重启，回复“已重启”。先核验本目录 `verify_runtime.py` 的 v9u UUID、BCS native-only 策略、三项新计数和用户态库，再确认采集器已启动，届时通知用户手动睡醒测试。验收优先看没有超时/重置、新 busy 计数保持 0、正常 CSB 与 surface 交接；不主动制造丢提交来测试被拒绝的人工完成。若自然复发，保留首故障 trace，再确定停在工作位图、上下文映像、描述符提交还是硬件完成阶段。
