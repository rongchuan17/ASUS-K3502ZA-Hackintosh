# CCS 与 BCS 追加隐患排查及修复报告

日期：2026-12-10，Asia/Shanghai。工作目录为本报告所在的独立增量目录；原始基线、历史快照和旧源码未覆盖。

## 结论与验收边界

本轮沿着“命令编码 → 显式排队 → 提交/延迟激活 → CPU 等待 → GPU 缓存可见性 → CSB 原生完成 → 跟踪释放”继续追查，确认并修复了下文八类边界隐患。部分问题在实际 GPU 上复现，另一些通过直接包含真实源码的 CPU 故障注入或源码提取模型确认；证据级别分别列出。

最终用户态版本为 **libv9mtlinitfix 4.6 + libv9hdr10sync 4.3**，内核候选为 **v9x-native-completion-bank-guard**。 **实际交付：两库已安装，v9x 已写入 EFI 并独立读回；候选 25 组通过。但安装期间首次捕获旧内核的一次真实 BCS 信号量等待超时，安装后验收已停止，尚不能宣称 BCS 全部根治。用户选择稍后重启、先交付报告。** 用户态按候选和安装后两阶段分别验收；部署及实测最终状态见文末“实际交付状态”和同目录回执。

**当前运行内核与 EFI 中的候选必须区分。** 本轮开始时实际仍加载 v9u；上轮写入 EFI 的 v9w 尚未重启。本轮 v9x 延续 v9w 的 BCS/CCS 原生完成策略，并新增 bank 越界保护。未重启前，不能声称 CCS 原生完成策略、v9x bank 保护、物理睡醒稳定性已经在内核运行中生效或完成验收。

## 一、使用的依据

- 已读归档入口、当前已验证基线说明，以及用户指定的 `20261209-2212-显卡与系统全面深度隐患审计报告/K3502ZA驱动与macOS搭配深度审计报告.md`；运行态版本以本轮实读和最新增量回执为准。
- 对比上一轮 mtl 4.5、HDR 4.2、v9w 及当前实际 v9u，保留所有历史产物；新源码、差异、构建、失败尝试、验收和备份均独立存放。
- Apple 的 [`enqueue()` 文档](https://developer.apple.com/documentation/metal/mtlcommandbuffer/enqueue())说明显式 enqueue 会先预留队列位置；[`commit()` 文档](https://developer.apple.com/documentation/metal/mtlcommandbuffer/commit())说明尚未排队的提交会隐式排队。先 enqueue、后逆序 commit 是需要正确支持的工作流。
- [Metal 同步事件说明](https://developer.apple.com/documentation/metal/about-synchronization-events)支持在 GPU 上等事件并由后续其他队列提交发出信号。这种工作流不能被补丁额外加入的 CPU 完成等待阻断。

## 二、新确认的八类问题与处理

| 编号 | 问题与影响 | 证据 | 最终处理 |
|---|---|---|---|
| 1 | 事件等待前驱仍被当作可安全 CPU 等待的任务。后续相反引擎提交会卡住约 250ms，阻碍同一线程提交信号任务 | mtl 4.5 原码 CPU 对照；实机事件链提交 259.066ms | flight 增加依赖状态；有事件/未激活/显式排队依赖的队列不进入危险 CPU 等待，身份保留到真实完成 |
| 2 | HDR writer 自己没有 waitEvent，但其前驱有等待；提交后的 waitUntilCompleted 忽略继承依赖，可阻塞未来信号提交 | HDR 4.2 原码对照；实机 218.603ms 且触发测试救援线程 | HDR 提交后及 deferred 提交后的额外 RAW 等待，统一检查当前 flight 是否可安全 CPU 等待 |
| 3 | 显式 enqueue 的元数据登记时机及 pending→flight 移交存在可见性空档；逆序 commit 会被错误等待 | 源码检查、CPU 模型、实机逆序提交 258.690ms | 在原生 enqueue 之前登记；MTL 保留旧标记直至 flight 可见；HDR 在同一把锁中完成 pending 移除与 flight 插入 |
| 4 | 私有 commitAndWaitUntilSubmittedWithDeadline 返回 false 时，TLS deferred 上下文被当作激活成功依据 | 真实源文件 CPU 对照，分别确认 MTL 无效等待与 HDR 不安全等待 | wakeOnCommit 与实际返回结果分别处理；false 保持未激活，true 才发布；false 不代表取消，不伪造完成 |
| 5 | flight 分配失败可能让已有 pending/CB 跟踪从队列视图消失 | calloc 故障注入；两库均检查失败时标记仍存在，完成后归零 | 复用已有标记，不额外分配；完成回调或 dealloc 清除；保留动态资源所有权，不提前释放 |
| 6 | 新出现的依赖虽改变了冲突判定，却没有唤醒已经睡在条件变量上的线程，可能仍耗尽原 250ms 等待 | 两库的受控双线程测试 | enqueue 标记及提交移交可见后通知等待者；保持原来的锁顺序与超时保护 |
| 7 | 直接取消 CPU 等待会丢掉该兼容补丁原本依赖的缓存可见性保障。暂缓激活 CB 也必须在真正提交之前准备刷新 | 第一版 GPU 候选在 P1-2b 出现 1/20 次读脏；候选未部署。最终增加正常 GPU 刷新命令后重跑通过 | 对已知事件/排队依赖链，以及 wakeOnCommit=0 的脏 CB，在 commit 前追加对应 GPU 尾部刷新；只有实际成功才清脏，单独导出成功/失败计数 |
| 8 | CSB guard 先按 bank 索引取 EL 指针，再检查索引范围。索引 2 与对象索引字段位置重叠，更大索引可能越界/解引用无效地址 | 实际函数提取，ASan/UBSan，bank=2/3/INT_MAX/UINT_MAX 与毒化描述符测试；实机未观察到异常 bank | 对三个 CSB 处理入口，在计算槽位和读取描述符之前拒绝 idx>1；仅增加 RAM 事件 1076 和诊断计数，不强行切 bank、不复位 GPU、不报假完成 |

第 7 项非常关键：**“不卡顿”并不足以说明同步正确**。因此保留第一次失败候选及完整输出，没有将其作为成功版本交付。

### 两次中间尝试的留证

- `attempt-01-skip-without-tail-flush/`：仅跳过危险 CPU 等待的方案，P1-2b 检测到 1/20 次读脏，已否决，未安装。
- `attempt-02-pre-wakeup-and-old-fixture/`：GPU 数据用例通过，但旧 Syphon 测试仍只识别 V42_FORCE，错误地期待新候选不安装钩子。随后只将测试的强制版本标记改为 V43_FORCE；钩子和数据正确性断言保留。
- `phase-03-pass-before-held-tail-extension/`：25 组已通过的中间阶段；最后纳入 wakeOnCommit=0 刷新条件后，又对最终二进制完整重跑。

## 三、扩大排查覆盖的范围

| 方面 | 本轮检查与结果 |
|---|---|
| BCS/CCS 完成语义 | v9x 保留 v9w 的 native-stamp-only。未恢复 synthetic retirement、未写假 stamp、未通过清队列掩盖未完成任务。物理生效待重启 |
| CSB 活跃/待切换槽位 | 保留既有 resync；22 份实际快照在模型中仍为 17 个无匹配事件拒绝、5 个 pending 匹配事件 resync 后原生转发一次 |
| 反事实对照 | 去掉 guard，22 例都会带无效 active EL0 进入原生校验；去掉 resync，5 个匹配 pending 完成无法处理。因此没有贸然删除保护或 resync |
| 原生所有权与提交 | 相比 v9w 只有 kern_gen11.cpp 改动；调度、ExecList 原生提交、resync 及原生完成策略头文件保持一致。没有重复原生提交或延迟保存内核参数 |
| ForceWake/ACK | 实机 guard=1，ACK timeout=0；引用计数当次实读为 0，无 underflow/leakdrop 的既存异常证据。未增加新的 MMIO 访问 |
| BCS prepare/switch/idle | 两类等待超时为 0。没有以超时直接返回、强制 LOAD 或重复提交方式处理引用所有权不明的路径 |
| 同 CB 引擎转换 | 维持原 Render↔Compute 刷新与 signalEvent/present 保护；nil encoder、同步资源不可用、失败保留脏状态均经 CPU 故障注入 |
| 多 CB / 多队列依赖 | 普通独立提交仍保留原同步等待；有 GPU 依赖的提交避免额外 CPU 等待，并补 GPU 尾部刷新；实测逐像素校验 |
| enqueue / deferred / deadline | 显式排队、逆序提交、false/true 激活、继承依赖、等待者通知均有分支验证。未把私有 deadline 当作任务取消依据 |
| 跟踪生命周期与内存 | 保留身份直到 native completion/dealloc；分配失败回退标记、资源 retain/release、完成后 tracking 归零经过 ASan/UBSan 测试 |
| 深度/模板/视图/MSAA | D16、D32、D32S8、视图、并行编码、2x MSAA、4x 深度模板 MSAA 回归通过 |
| 资源与并发 | capacity、concurrent、同步矩阵、audit14 全部通过；成功/失败刷新计数与实际候选库路径绑定，防止误测旧库 |
| HDR / IOSurface / Syphon | HDR 跨队列 RAW/WAR、BlitCopy、显式排队、事件路径及 Syphon CoreGL/LegacyGL lazy hook 检查通过 |
| 视频链路 | H.264/HEVC 系统硬编回归通过；AV1/VP9/H.264 的 10 组硬解、271 帧与软件参考帧哈希逐帧一致，含 4K、10bit、奇数尺寸及 show-existing 样本 |
| 显示与低功耗边界 | 延续既有 plane timeout 防护，未打开 GPU D3/显示低功耗破坏性开关，未改启动参数；未自动发起睡眠或重启 |
| 运维与留证 | 发布清单、源码/产物哈希、安装漂移拒绝、双文件失败恢复、EFI 回退、健康检查/OTA 恢复源、只读采集器一起核对 |

## 四、实机数据与测试证据

### 新增依赖链的对照

同一台 GPU、同一当前运行内核 v9u；基线为已安装的 mtl4.5/HDR4.2，最终候选使用独立库路径加载。不同阶段存在正常的调度时间波动。

| 场景 | 基线提交耗时 | 最终候选提交耗时 | 数据校验 |
|---|---:|---:|---|
| 事件等待 Compute → 后续 Render，信号任务稍后提交 | 259.066ms | 0.561ms | 4096/4096 像素 |
| 事件前驱 → HDR writer，信号任务稍后提交 | 218.603ms，救援线程触发一次 | 0.103ms，救援 0 次 | 4096/4096 像素 |
| 显式 enqueue 后逆序提交 | 258.690ms | 0.011ms | 4096/4096 像素 |

基线测试设置了受控救援线程，避免为了证明死锁而永久阻塞 GPU。基线输出中的 PASS 表示像素正确且对照收集完成，**不表示不存在被观察到的提交停顿**。最终候选采用严格模式，要求无救援、提交低于 100ms、像素正确。

最终候选 25 组：15 组能力/图形/同步/HDR/硬编/新增依赖测试 + 10 组硬解。每组记录 before/after GPU 指标、stdout/stderr、退出状态和新增诊断报告；出现 GPU recovery、首故障冻结、新报告或超过 50s 会停止测试。候选最终全部通过，271/271 帧匹配，encoder/resource/dependency-tail failure 均为 0。

关键证据：

- `qualification.json`：将最终源码、候选库、内核构建和测试输出绑定；明确测试实际运行内核仍为 v9u。
- `candidate-test-summary.json`、`candidate-decode-summary.json`、`tests-candidate/`：最终候选 25 组明细。
- `evidence/final-mtl_dependencies.txt`、`final-hdr_dependencies.txt`、`final-sync_failures.txt`：真实源文件 CPU 与故障注入测试。
- `evidence/final-*_legacy.txt`：旧源码问题对照。
- `test_csb_bank.cpp`、`csb-extraction.json`、`evidence/csb-bank-mode-{0,1,2}.txt`：bank 检查、真实快照及反事实范围。
- `evidence/test_deploy_efi.txt`、`test_deploy_library.txt`：完整安装、幂等、漂移拒绝、失败恢复验证，包含第二份库 rename 失败后的双库恢复。

## 五、发布身份、保留与复原

| 组件 | 身份 |
|---|---|
| mtl 4.6 | SHA256 `f0edef2c5869157cd113baa79d67c3a328370c38eeca7995dfd0588e01771d16` |
| HDR 4.3 | SHA256 `6c2b5fcc85b3a0599d54d7b85f5be7a27f3b7e82197920a8ce47af794d1cf8a0` |
| v9x UUID | `12312981-9ECB-3FD1-911F-E45535EFF3C5` |
| v9x binary SHA256 | `3677e1f2f96140754cdbda8ac02861a4e4f35229578ef2b9c5d3b0cb710149ee` |
| v9x EFI 名称 | `NootedGreenK3502ZACsbBankV9x.kext` |

- 系统安装路径仍为 `/Library/GPUBundles/V9AV1/`。新进程加载新 inode，已运行进程保留旧映射，需要正常退出重开或随重启统一加载。
- 双库上一版 4.5/4.2 保存在 `backup-before-install/`；每份严格校验旧哈希，拒绝覆盖未知漂移。单文件 rename 为原子操作；两份文件不是系统级跨文件原子事务，间隙存在，但任何后续错误会恢复已更换文件，安装回执记录结果。
- EFI 定位只依赖已核对分区 UUID `9C84351A-3C37-40DE-897C-8AA97861A58B`，不硬编码磁盘序号。新 bundle 完整暂存校验后才交换 config。
- EFI 保留上一阶段 v9w、已实际运行的 v9u 及回退配置；本目录另留 `rollback-v9w.kext` 和 `config.before.plist`。
- `evidence/archive-integrity.json` 确认当前已验证基线 EFI **180 文件**及原始 v9u **47 份源码**仍与原清单一致。
- 新健康检查和 OTA 入口位于本目录，mtl/HDR 恢复源同时绑定本次发布。旧历史脚本不覆盖，避免修改历史证据；后续使用本目录入口。
- 只读采集器增加 event1076 / xe-csb-*，严格匹配原文件后保存备份并更新。LaunchAgent、2 秒周期、32 份/48 小时退出限制保持，现有采集进程不强制重启；下次登录启用新脚本。

在本目录执行以下命令可分别恢复到本轮开始前的双库及 EFI 阶段；都需要管理员权限，都不会自动重启：

```sh
sudo /usr/bin/python3 deploy_library.py rollback
sudo /usr/bin/python3 deploy_efi.py rollback
```

第二条恢复的是“本轮开始前已暂存的 v9w”。若需要进一步恢复当前实际已验证加载的 v9u，可在完成本轮 EFI 回退后使用上轮目录 `20261210-103028-BCS与CCS完成语义加固-v9w/deploy_efi.py rollback`；它同样检查精确前置版本。

## 六、尚未被本轮证据消除的边界

1. **内核实际加载及物理睡醒仍待正常重启验收。** 源码提取模型不能替代实际 GPU 原生引用计数、硬件中断、完整调度和跨睡醒测试；没有刻意制造 GPU 挂死来触发新 guard。
2. **不能唯一断言旧 BCS 超时的根因。** 候选测试期间无超时/冻结；随后安装期间新捕获一次 BCS 超时，详见新增第七节。原生提交中的 ForceWake、CSB、上下文引用、低功耗恢复仍需结合这个首故障继续关联。现有 resync 已有保留依据，没有盲删。
3. **保留原 BCS 速率熔断。** 超过既有阈值会进入冷却，可能使需要的刷新被跳过；本次新增 dependency-tail 失败计数如实记录，没有伪报成功。受测全部为 0，但持续高频依赖链下的性能与熔断行为尚无长时实机证明，不能宣称无条件同步保证。为避免重新引入 BCS 风暴，没有绕过该保护。
4. **极端内存不足仍有边界。** 本轮修复的是已有 CB/pending 状态转移时的 flight 分配失败；从第一笔记录就分配失败、Objective-C handler 自身无法分配等更极端情形，不能靠上述回退标记完全覆盖。真实回归没有记录到分配失败。
5. **private deadline 并非完整公开契约。** 已修复 false 返回值被误激活的问题；私有 API 在所有系统版本中的 deadline/后续激活语义、补丁额外同步的最坏耗时，尚无完整形式证明。
6. **测试是有限样本。** 不覆盖所有应用、所有可选 Metal API、任意资源别名/跨队列组合或 24 小时持续高负载。HDR 旧版无限 RAW 等待中，已知继承依赖的阻塞已修，但未知依赖图仍需具体复现进一步收敛。

这些边界没有被包装成“已经全部根治”。已确认可验证的问题已处理，未证明安全的内核强制恢复和破坏性低功耗调整没有实施。

## 七、新捕获的真实 BCS 超时：尚未根治，已完整留证

这一节是最终结论的必要修正，优先于前面候选阶段“未出现超时”的阶段性观察。

### 时间线

时间通过 CLOCK_UPTIME_RAW（与内核 mach_absolute_time 的纳秒口径一致）及当前墙钟校准，约有毫秒级采样误差：

| 时间（北京时间） | 事件 |
|---|---|
| 11:50:05 | EFI 已完成 v9w→v9x 文件及 config 更新；实际运行内核仍为 v9u |
| 11:50:13.016 | BCS ring32 提交 stamp `0x1060fc`；最后 CSB 原始 lo=`0x03ff801c`、hi=`0x00030004` |
| 11:50:15.809–15.825 | 两份新库的暂存 inode 创建及 rename 时间；任务提交早于新安装文件的创建 |
| 11:50:18.018 | 首故障 event9000 冻结：index32，submitted=`0x1060fc`、returned=`0x1060fb`，相差 1 |
| 11:50:51.910 | 安装后第一组测试的 before 快照已是 frozen=1。因此不能将首故障归因于这组测试触发 |
| 11:51:31 | 完整根属性、GPU 属性、轨迹、超时记录及内核/进程现场另存到本目录 |

### 已能确认与尚不能确认的内容

- 当前实际内核仍为 **v9u UUID 4008234D-CBD0-3FCF-80CD-FE27B7BA89BE**，v9x 尚未执行。不能把它算作 v9x 实机失败，也不能算作 v9x 已解决的问题。
- 依据 [Linux i915 的 Gen12/TGL CSB 字段定义](https://cos.googlesource.com/third_party/kernel/+/refs/heads/contrib/main-R101-cos-5.15-spr-emr-support-2/drivers/gpu/drm/i915/gt/intel_execlists_submission.c)，上半字最低四位为 context-switch detail，值 4 表示等待 semaphore。最后事件应按“GPU 等待信号量”调查，不能当作“任务已完成但缺通知”直接补 stamp。
- 原生转换结果为 `0x888 / 0x600000c0`；超时现场 submitted 与 returned/cached 不一致，native active 查询中的端口为空。端口为空本身不足以证明 batch 已执行。
- `recoveryCount=0`、ACK timeout=0、BCS switch/idle-wait timeout=0，但 `xe-bcs-synthetic-retire-blocked=1`、`xe-fw-underflow=4`。后者是 ForceWake 保护拒绝额外 put 的观测，不能在没有调用链证明时直接判为本次 semaphore 等待的根因。
- 时间线证明故障任务提交早于新库实际安装文件的创建，且早于安装后测试。但它不能单独证明哪一个应用或依赖对象导致了等待，也不能排除候选测试、旧应用长时间积累等更早因素。
- 既有 batch-v8 留证只针对早期 stamp=3，image-v5 也为先到先得的有限槽位，不能据此还原本次 stamp=0x1060fc 的完整命令流和等待地址。缺少等待地址/目标值及产生该信号的任务身份，**目前不能安全写出唯一根因修复**。

### 已采取的处理

1. 立即停止继续压力测试，完整保存现场；没有清除 frozen、补完成 stamp、强制复位 GPU或改变低功耗开关。
2. 保留已通过候选验证的双库与已独立读回的 EFI 候选，同时保留双库 4.5/4.2、EFI v9w 和实际 v9u 回退；安装本身的哈希、签名、配置和回退核对已完成。
3. 安装后测试输出保留在 `tests-installed/`。capabilities 的功能输出通过，但监控在已冻结现场阻止继续；AV1 测试被终止。这些记录**不计入通过的 25 组候选测试，也不标为安装后验收通过**。
4. 记录测试控制器的限制：旧入口对“启动前已冻结”缺少预检，曾在子进程已结束附近发出终止操作并出现 PermissionError；随后 shell 又进入下一条解码命令。发现后已停止所有负载，没有再继续执行整套测试。后续重启验收应先通过严格运行态检查，再在新的独立验收目录运行，避免覆盖这次现场。
5. 用户明确选择“稍后重启，先交付报告”，因此本轮停在**已安装、候选通过、真实 BCS 根因及重启后验收待继续**。

关键文件：`首次故障专项分析.json`、`analyze_first_fault.py`、`captures/20261210-115131-636025-manual/`、`evidence/fault-root.stdout`、`fault-accelerator.stdout`、`fault-kextstat.stdout`、`tests-installed/capabilities/before.json`。

## 实际交付状态与下一步

`最终交付状态.json` 和 `apply-all-receipt.json` 记录最终阶段；`installed-efi-with-local-rollback-verification.json` 的候选/两代回退读回均为 true。两份实际系统库哈希与本次发布一致，采集器已保存旧件并更新，下次登录生效。

**候选 25 组通过 / 安装文件核验通过 / 安装后全套 GPU 与睡醒验收未完成 / 真实 BCS semaphore 超时未根治。** 不应将这四个状态合并成“全部正常”。

本轮用户选择不立即重启，未执行自动重启或睡眠。之后保存工作并正常重启，再在本目录先执行：

```sh
/usr/bin/python3 verify_runtime.py
/usr/bin/python3 capture.py once
```

严格检查应确认 v9x UUID、BCS/CCS native-stamp-only、bank 诊断属性和首故障未冻结。如果不通过，先保存证据再处理，避免继续施加 GPU 负载。通过后，另建带新时间戳的安装后验收目录跑原 25 组及一次正常物理睡醒。

后续若同类超时复现，需要面向本次实际失败 stamp 的同步、受限、无副作用的命令流/等待对象留证，才能区分等待源缺失、依赖循环、缓存可见性与原生调度问题；不能靠 active slot 为空或恢复计数为 0 推断任务成功。
