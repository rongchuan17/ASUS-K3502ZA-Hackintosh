# BCS / CCS 分析处理与验收说明

2026-12-10，Asia/Shanghai。基于实际加载的v9u及10:12开始的全面隐患复审，独立保存本次修复、测试、部署和回退。原v17、v9u、mtl 4.4及此前所有故障证据保留。

## 当前处理结果

**已安装用户态mtl 4.5；v9w内核已写入内置EFI并独立重新挂载回读通过，尚未重启加载。** 当前正在运行的内核仍是v9u，因此CCS人工补完成在当前内存中的旧内核里仍保留，不能把EFI写入成功说成CCS新策略已经生效。

本次修复两处确定问题：

1. **删除诊断补丁对CCS的人工补完成。** 新v9w将CCS与BCS统一为`native-stamp-only`，不再根据空槽位、无进展或经过几个超时周期就把提交stamp写成已完成；原生提交、CSB处理、原生完成通知继续工作。
2. **修正RCS/CCS同步排水在encoder创建失败时误报成功。** 新mtl 4.5只有必要encoder及同步命令均成功编码后，才增加成功计数并让调用方清除脏跟踪；失败保留跟踪、恢复线程局部重入标记，并通过新接口记录失败。

**这属于完成语义与错误处理加固，不是已经证明解决了最初BCS绿屏的所有根因。** 如果硬件以后真的丢提交，新策略会保留“未完成”状态，画面仍可能等待；它避免把未执行/未完成的结果虚构成成功。

## BCS与CCS分别分析

### BCS：保留已经验证的源头保护，不改变未知的队列所有权

处理前实机仍为v9u，BCS switch/idle等待超时、ForceWake最终ACK超时、GPU恢复计数和首次故障冻结均为0。上一轮24组图形/媒体短测及今晨同次boot的整夜睡醒也正常；没有新的失效现场支持另一套调度重试或强制复位方案。

从当前源码及已保存的精确原生反汇编可确认：

- `prepareExecListAndSubmit`涉及上下文引用及队列状态。超时后直接返回、缓存原始参数延后调用、重复原生提交或强制LOAD，都需要完整撤销与所有权证明；本轮没有足够证据这样改。
- v9u已经关闭BCS人工完成。它仍保留早前PSMI、ForceWake复用域ACK确认、单EL提交与plane恢复保护。这些关键函数在v9w中保持原样。
- CSBX不自动等于丢任务。最新CSB专项对22条过夜记录的复核仍支持保留guard与A2I重同步；本次没有关闭guard或强行放行无效EL0。
- 部分显卡异常路径可以`GPURestartSkipped`而不增加recoveryCount；因此验收同时看真实数据、等待计数、UI timeout与首故障trace。

本次与BCS直接有关的改变是修复用户态同步排水的虚假成功，并保留已有源头保护与故障留证。250ms等待上限、限流熔断及额外HDR完成等待没有在缺少独立对照的情况下改写；这些仍是上一份报告记录的条件边界。

### CCS：人工推进stamp不等于计算已经执行

旧v9u的`ASUSUiTimeoutDiag::evaluateCcsOrphan`在CCS索引24..31、三轮无进展且槽位为空等条件下，可以令`outStamp=after.submitted`，随后调用原生`signalDisplayStampUpdate`。该原生入口会写完成stamp并通知下游，**不会重新执行丢失的Compute工作**。

这存在两类语义风险：未执行的计算被报告完成；判定后若真实进展发生，随后写入旧stamp也缺少防回退保证。现有日志的retiredTotal=0，不能说本次开机已经发生数据损坏，但该风险不应继续默认保留。

v9w移除了该诊断模块中用于人工完成的函数地址解析、许可判定及实际调用链。超时包装只采样、调用原生函数、记录返回后状态和计数，不再持有人工写完成stamp的入口。原生函数仍按原参数调用一次、原返回值原样交还。

这没有关闭CCS引擎、Compute编码器或正常完成通知，也没有用CPU软件渲染替代GPU。

## 内核v9w具体范围

在v9u的47个源文件中，仅4个文件不同：

| 文件 | 改动 |
|---|---|
| `ASUSUiTimeoutDiag.hpp` | 删除人工完成路径，保留超时观察及原ABI状态，分别记录BCS/CCS超时入口计数 |
| `ASUSUiTimeoutInstall.hpp` | 删除人工完成符号解析，发布CCS/BCS原生完成策略及关闭人工回收的状态 |
| `ASUSWakeSourceTrace.hpp` | 首故障冻结从BCS 32..35扩大到CCS/BCS 24..35，区分engine 1/2 |
| `kern_gen11.cpp` | 更新build标识，并由已有worker发布CCS计数；提交、CSB、ForceWake和显示策略不变 |

原`asus-ui-timeout-v1`仍是2848字节、孤儿状态仍是328字节，wake trace仍是163872字节/4096条/40字节记录，未增加MMIO寄存器地址、硬件写入、等待上限或调度钩子。

新增/明确的运行态判据：

```text
asus-bcs-wake-source-build = v9w-native-engine-completion
asus-bcs-completion-policy = native-stamp-only
asus-ccs-completion-policy = native-stamp-only
asus-bcs-orphan-retire-enabled = false
asus-ccs-orphan-retire-enabled = false
asus-ccs-orphan-enabled = false
xe-ccs-synthetic-retire-blocked = <超时入口观察计数>
```

`*-synthetic-retire-blocked`保留兼容命名；本版它表示进入原生完成策略的超时观察次数，不是人工完成次数、不是唯一故障数，也不能单独证明发生了丢提交。

首个BCS或CCS超时都会冻结同一trace，`fault_index`和engine区分来源。第一处已冻结后不再被后续故障覆盖。该trace仍是有限环形窗口，不是整次开机所有GPU命令的完整历史。

## 用户态mtl 4.5具体范围

保留4.4的动态CB/ticket跟踪、Depth兼容修复、进程排除、限流和超时策略，修改三类排水的成功条件：

- Managed+IOSurface：Blit encoder非空且至少编码了一条有效资源同步，才计成功。
- Private路径：Render清除encoder和后续Blit同步encoder都必须建立；Render失败时不再继续建立后续Blit来冒充完整同步。
- CCS→RCS：Compute写同步纹理和后续Blit同步encoder都必须建立；Compute失败时不再继续后半段。

新增只读统计接口：

```c
void v9mtlinitfix_get_failure_stats(uint64_t *encoder_failures,
                                  uint64_t *resource_failures);
```

线程局部`t_in_preinit`在这些正常返回的失败分支恢复为0。失败不会计入成功排水，也不会由这些调用方清掉相应脏跟踪。CPU测试还验证了之后一次成功重试才清理状态。

**边界：**这不承诺任意资源耗尽后都能自动恢复、不回滚已经编码的一半命令、不向应用伪造完成，也没有加入无限等待或无条件重复提交。应用能否在实际OOM等情况下恢复仍需更完整的错误传播机制，本轮只修正确定的错误成功判据和可观测性。成功排水计数表示命令已编码，不表示GPU已经执行完毕。

## 验证结果及强度

### 精确源码CPU测试

两个测试均使用实际候选源文件，ASan/UBSan通过，不创建Metal device，不提交GPU任务：

1. **完整内核诊断包装测试**：CCS/BCS 12个索引各40轮，原生超时函数恰好调用一次、返回值原样保留、未发生人工stamp推进；原生真实进展仍可观察；竞争owner和非法索引按原路径透传；首个CCS/BCS故障冻结范围与ABI通过。原生回调和内存读取使用受控合同模型，不模拟真实GPU调度。
2. **用户态失败测试**：Managed、Private、CCS的必要encoder缺失均不报成功；前半失败不建立后半encoder；transition、signalEvent和present失败保留脏状态；有效重试才清理。模型累计8次encoder失败、2次资源失败，统计接口准确。

见[内核测试](evidence/test-kernel-native-completion.txt)、[同步失败测试](evidence/test-sync-failures.txt)。

### 实际GPU候选回归

独立进程预加载mtl 4.5，使用候选专用force变量及旧库disable，避免两份mtl同时安装Hook；HDR 4.2继续使用当前已安装版本。需要统计定位的两份夹具只复制并调整统计库路径/候选force识别，未改旧夹具。

**24组全部通过：**

- OpenGL离屏绘制、D16/D32/D32S8、parallel/Load/视图、2×与4×多采样深度读取。
- 20项Metal同步、14项原审计回归、270活动CB/12张surface/晚创建Q2、DontCare SSBO、4线程80组并发、HDR/跨队列/Syphon与事件防等待环。
- H.264/HEVC编码与回解、VUI/封装检查。
- AV1/VP9/H.264 10组真实硬解：271帧与参考哈希一致，包括4K、8/10-bit、奇数尺寸和show-existing-frame。

每个进程退出时额外核对失败统计确实来自本次候选库，均为encoder=0、resource=0。前后GPU恢复计数均0、surfaceCount均15，无新增诊断报告、无首故障冻结。

**这些真实GPU测试运行时的内核是v9u。** 它们证明mtl 4.5的实际行为及中间组合可用，不构成v9w已经实机加载的证明。

### 部署事务与实际落盘

- 临时EFI夹具：完整kext暂存、只切换BundlePath、幂等、精确回退v9u、拒绝外部漂移、写后校验失败恢复旧配置，均通过。
- 临时用户库夹具：安装/重复安装/精确回退4.4、未知版本拒绝、写后验签失败自动恢复和暂存清理、源文件哈希保护，均通过。
- 候选资格清单绑定发布文件、源文件、CPU/GPU证据的哈希，部署前重新核对。
- 10:44:57完成内核EFI切换，10:45:08完成用户库安装。内置分区按GPT UUID核对，未仅凭`disk0s10`判定。
- 独立重新挂载回读：新配置、完整v9w包、EFI保留的v9u/旧配置，以及本目录独立v9u回退包均匹配；随后卸载。
- 配置语义只变更一个NootedGreen BundlePath，36项启用kext不变，boot-args不变。

部署后又在**新启动、自动加载线上4.5**的进程中执行回归；最终结果以[安装后14组汇总](installed-test-summary.json)与[安装后10组解码汇总](installed-decode-summary.json)为准。这一阶段没有通过预加载候选库代替线上库。进程退出统计探针本身不安装图形Hook。 最终安装后也为24/24组、271/271帧匹配，所有失败统计为0，未新增GPU诊断报告或首故障冻结。

## 精确身份

| 项目 | 预期 |
|---|---|
| 内核kext | `NootedGreenK3502ZANativeCompletionV9w.kext` |
| 内核UUID | `D005A905-3CD4-3B5C-A83E-359B1C3BF3CA` |
| 内核二进制SHA-256 | `ede33033ec91eb147233d154af5b7d9193484b659bd0f1cd84662f9b4d5200b7` |
| 新config SHA-256 | `3de03d99a2d903ac728370907eda9aa5a1ec64959708880114d1e09473cf0a57` |
| mtl 4.5 SHA-256 | `09d10f8870ec81533e0057a54d09b4c2c2d964526f9df73fda13d08c02656cc2` |
| HDR 4.2（未改） | `9850d34aa66a5bfb2ebc9296f2ec36fb6d23987a0c4f72c4ade4d9668c38b408` |
| 回退内核v9u UUID | `4008234D-CBD0-3FCF-80CD-FE27B7BA89BE` |
| 回退mtl 4.4 SHA-256 | `ee360fdb43ec651ed3e07dbdd0deeb08261aa61c35c4606d3cca739c92e08bd9` |

## 已更新的维护与留证入口

本目录提供与本次发布匹配的`verify_runtime.py`、快速体检及OTA只读预检/复原入口。mtl权威恢复源已指向4.5，HDR仍引用此前4.2的已验证产物，不复制覆盖旧历史权威目录。

现有只读采集器脚本已在旧哈希严格匹配、保存原件之后更新，补识别CCS首故障及`xe-ccs-*`。LaunchAgent配置、2秒周期和当前进程均未改变；新脚本将在下次登录/重启启用。仍保留32份/48小时退出限制，不是永久监控。

旧健康脚本仍有历史UUID/4.4期望，后续应使用本目录维护入口。**重启之前直接运行本目录严格体检会把尚未加载的v9w判为未通过，这是准确的待激活状态，不是当前驱动突然损坏。** 需要核对当前阶段时用：

```bash
python3 verify_runtime.py --allow-pending-reboot
```

它会明确输出`state=pending-manual-reboot`、`all_passed=false`，并将已通过的当前阶段检查与待生效项分开，避免误报整体验收通过。

## 接下来必须完成的实机验收

1. 保存工作后正常重启。不要热卸载/重载这个Lilu显卡插件。
2. 回来先核对`verify_runtime.py`默认严格检查：v9w UUID、两个native-only策略、CCS人工回收false、新计数、mtl 4.5实际文件与采集器。
3. 确认加载身份正确及GPU状态正常后，再做一次用户手动睡眠/唤醒，核对显示、键盘和原生提交/完成推进、零超时/零恢复/无新增故障报告。
4. 若自然出现故障，保留第一个CCS/BCS冻结窗口及UI timeout记录，按fault index和engine区分；不要清空证据、人工推进stamp或盲目强制复位。

本轮没有发出睡眠、注销或重启请求，**v9w实际加载和睡醒验收仍待用户正常重启后继续**。已有应用会继续持有旧mtl inode，正常重启会统一切换新用户库与新内核，不能从磁盘哈希推断所有旧进程已更新。

## 回退

本目录独立保留：`rollback-v9u.kext`、`config.before.plist`、`backup-before-install/libv9mtlinitfix.dylib`。EFI内也保留v9u及`config.rollback-v9u-20261210.plist`。

在本目录执行以下管理员操作可分别精确回退；脚本拒绝未知漂移，不触发重启：

```bash
sudo /usr/bin/python3 deploy_efi.py rollback
sudo /usr/bin/python3 deploy_library.py rollback
```

回退EFI后需要下一次正常重启才改变已加载内核；回退用户库也不会替换旧进程中的已有映射。v17及更早版本回退材料未删除。

主要证据：[部署总回执](apply-all-receipt.json)、[独立EFI回读](installed-efi-with-local-rollback-verification.json)、[资格清单](qualification.json)、[当前阶段运行态](evidence/runtime-after-stage.json)、[源码范围审查](source-review.json)、[本目录完整性清单](SHA256SUMS-交付时点.txt)。
