# 显卡潜在问题与绿屏链路深查：v9t 修复及待验收项

本轮从 2026-12-09 23:58 开始，2026-12-10 00:16 完成 EFI 写入，时区 Asia/Shanghai。

**新增确认一处源代码缺陷：唤醒显示平面等待新画面的 5 秒超时分支，绕过旧缓冲区格式和映射校验。v9t 已修复该分支，并继承 v9s 的 ForceWake ACK 并发修复。当前内核运行的仍是 v9r；两项内核修复尚待正常重启加载和手动睡醒验收。不能宣称绿屏根因已经彻底排除。**

## 现场证据与可能的绿屏链路

重新对齐 20:17 故障日志后，发现问题发生在唤醒初期：

| 时间（12 月 9 日） | 原始记录与含义 |
|---|---|
| 20:17:41.991 | powerd 记录 wake start |
| 20:17:42.050 | FB0 Sleep → Wake |
| 20:17:43.616 | stamp 523107 等待 1 秒失败，GPU 仍为 523106；据等待时长推算，等待约在唤醒后 0.625 秒开始 |
| 20:17:44.605 | AppleIntelFramebufferDiags 电源回调已等待 2000 ms |
| 20:17:47.618 | 同一 stamp 最终超时 |
| 20:17:50.807 | stamp_idx 32/type 4 找不到关联 channel |

原始日志位于 `../20261209-2023-睡眠唤醒绿屏现场记录/`，行号与节选保存在 [historical-failure-timeline.json](historical-failure-timeline.json)。这不是“唤醒后使用许久才卡死”的样本，而是早期提交/完成链路没有推进。

另一份正常唤醒跟踪显示：原生恢复阶段先出现 RGB2101010 控制值 `0x82000400`、pending surface 为 0，硬件还保留睡前 surface `0x47ff4000`；旧地址校验事件 616 仅为 1（几何符合，映射/地址兼容条件未全部通过）。随后约 0.415 秒，原生驱动提交新 surface `0x4db25000`，以 RGB8888 控制值 `0x84000408` 正常解除显示屏蔽。证据为 `../20261209-2140-睡眠绿屏源头排查/edp-sleep-events.json`。

由此得到待验证链路：**早期 BCS0 不推进 → 新的完整画面迟到 → 超时分支启用旧 surface，可能与恢复期控制格式或映射不匹配 → 错色/绿屏。** 前两份样本分别支持卡死时序和正常显示交接，尚无同一故障样本同时证明完整链路；没有把正常样本当作绿屏现场。

## 已修复的两处缺陷

### ForceWake 引用可早于硬件 ACK 就绪

v9s 已离线证明：首个线程增加域引用并发出唤醒请求后，在等待 ACK 前释放引用锁；另一个线程发现已有引用便返回，可能早于 ACK 访问寄存器。部分域复用也存在同样窗口。

v9t 原样继承经过提取代码 ASan/UBSan/TSan 测试的 v9s 修复：调用者等待所有请求域的 ACK，包括复用域；仍只在引用从 0→1 时写请求，保持释放语义。没有新增永久 ForceWake、GPU 重置或电源策略变更。原有最终 ACK 超时的日志/返回策略保留，因此不保证消除所有硬件唤醒失败。

源代码对比确认 ForceWake 修复函数与 v9s 相同；详细测试见 `../20261209-2340-BCS-ForceWake并发修复-v9s/`。上游 i915 的锁与 ACK 顺序也可作为独立对照：[固定版本 intel_uncore.c](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/8934827db5403eae57d4537114a9ff88b0a8460f/drivers/gpu/drm/i915/intel_uncore.c)。

### 5 秒超时不能证明旧画面可以安全显示

旧 `asusWakePlaneTimeout` 直接把当前硬件 surface 交给 `asusReleaseWakePlane(...,2)`；后者只检查非零地址、plane enable 与 pipe active，随后写入保存的 control 和 surface。它没有复核旧画面的格式、布局和映射。早期恢复路径即使拒绝旧地址，也会在该超时分支失去保护。

v9t 在超时复用旧地址前增加以下检查：睡前 plane 有效、格式和 tiling 一致、stride/size/offset 一致，以及既有 GGTT 三页采样映射一致。不符合时保留显示屏蔽，等待原生有效 surface 提交；记录事件 666 的 reason=3，并增加 `xe-plane-timeout-deferred`，不重复启动超时循环。

正常不同地址的新画面提交保持原路径。超时后，同地址的原生提交若重新满足兼容检查，也能解除屏蔽，避免把合法地址复用永久挡住。新增 helper 使用已有寄存器读方法，没有新增寄存器地址、hook 或定时轮询。

**限制：** 三页采样仅是有界兼容检查，不是整幅缓冲区所有权证明。如果 GPU 一直不产出有效画面，本修复可能表现为继续黑屏；它不能代替修复 BCS0 本身。如果原生同地址重映射导致采样变化，保守策略也可能继续等待不同地址，须在实机验证。这一取舍用于避免已知不安全的旧画面强行显示。

## 其余潜在问题的判断

| 项目 | 本轮结论 |
|---|---|
| Depth/Hi-Z | 已安装的 mtl 4.4 与 HDR 4.2 哈希符合前一专项验收。Depth 兼容修复的纹理读回、深度/模板、多采样与并发验收见 `../20261209-2250-BCS睡醒与DepthHiZ专项/修复与验收说明.md`。没有重新启用原生 Hi-Z resolve；既知内核布局不兼容路径仍禁用。 |
| 视频/YUV 与 Render→Compute 同步 | 前一专项已验证；本轮复查 render attachment 跟踪包含全部写入附件，未发现“只有 ShaderWrite 才跟踪”这一疑似缺陷。未为未经证实的问题添加新 hook。 |
| BCS 提交忙状态 | `xePrepSubmit` 等待上限后仍进入原生提交，是后续需要故障 trace 核验的风险点。直接丢弃或重发提交涉及队列与 fence 所有权，当前证据不足，未改动。 |
| orphan retirement | “引擎 idle 不等于实际复制完成”仍是需关注的恢复语义边界；原绿屏时恢复入口未启用，已有正常样本 retired=0，不足以认定它造成该次绿屏。 |
| 内存统计 | 初始快照中有较大 reusable orphan 统计和负的 inUseSysMemoryBytes；单次累计/有符号统计不能直接证明泄漏或扫描输出失效，未据此清空缓存或改显存上限。 |

## 构建、测试与部署证据

- 47 个源码文件中，v9t 相比 v9s 仅修改 `kern_gen11.cpp`；编译前/实际编译/编译后源码清单一致，签名验证通过。见 [source-review.json](source-review.json)、[v9t-from-v9s.diff](v9t-from-v9s.diff)、[build-summary.json](build-summary.json)。
- 从实际旧/新生产函数提取的受控 MMIO 测试共 20 个对照场景通过 ASan/UBSan：旧版不兼容超时 forced-enable=1，修复版为 0；覆盖正常新地址、有效旧地址、迟到提交、格式/几何/映射失配、无效 PTE、pipe inactive、取消与重复回调。结果见 [test-plane-asan.txt](test-plane-asan.txt)。这是主机模型验证，不能代替真实睡醒。
- 部署夹具验证完整包暂存、精确配置替换、幂等、拒绝外部配置漂移、写后校验失败自动恢复，以及完整 v9r/v9s 回退副本，见 [test-deployment.txt](test-deployment.txt)。夹具初次读取旧归档 root 权限备份受限，改用同哈希的可读原构建源；最终测试通过。
- 00:16 已写入内置 EFI `9C84351A-3C37-40DE-897C-8AA97861A58B`。36 项启用 kext、21 项启动参数保持不变，配置语义只切换 NootedGreen BundlePath。独立重新挂载回读，全包及回退配置均符合，完成后已卸载，见 [installed-efi-verification.json](installed-efi-verification.json)。
- 当前快速体检为 **PASS=52、WARN=0、FAIL=1**。唯一失败为“当前运行态未达到 v9t 预期”，与尚未重启一致；不能记作全部通过。用户态库哈希、LVPass/PS2Guard、恢复入口均符合，`recoveryCount=0`。见 [health-current-quick.txt](health-current-quick.txt)、[before-reboot-runtime.json](before-reboot-runtime.json)。沙箱内 ioreg 不可用后使用只读提权采集，未将空输出当作有效证据。

| 身份 | v9t 预期 |
|---|---|
| EFI 包 | `NootedGreenK3502ZAWakePlaneV9t.kext` |
| 内核 UUID | `ACF9ED9D-52AE-3919-A4E4-BC630F8AABB9` |
| 二进制 SHA-256 | `18e9151dd924adbaabe03c44fd4d1712a8cbbc8e4cb37a080d2706fdf647d39e` |
| EFI config SHA-256 | `5954777c14fa59166a9d1a7091db518dc2596917f8be8e23117231113f05741d` |
| 根属性 build | `v9t-fwack-plane-guard` |
| 根属性 timeout policy | `validate-old-or-await-native-fresh` |

## 重启后验收与回退

本轮没有执行重启或睡眠。请先保存工作、正常重启，之后回复“已重启”。先运行本目录 `verify_runtime.py` 核对 UUID、有效开关、ACK 与 timeout 诊断属性和用户态库，再确认采集器可用，届时通知你手动睡眠/唤醒。原故障样本约睡眠 15 分钟，后续应覆盖相近时长；此前 100 秒正常睡醒只能说明短睡路径通过。

保留的采集器读取相同 trace ABI，原 LaunchAgent 未被替换。本目录新版 `capture.py` 可补充读取 ForceWake 和 plane 诊断属性。重点对齐首次 BCS 超时之前的提交/CSB、事件 4601/4602、显示事件 664–667，以及 `xe-fwack-timeouts`、`xe-plane-timeout-deferred`。事件 666 reason=1 为原生提交释放，2 为兼容超时释放，3 为拒绝不安全超时释放；计数非零时必须结合后续画面是否恢复分析。

`deploy.py rollback` 经管理员授权可精确回到**最后实际加载的 v9r** 配置，而不是尚未实测的 v9s。EFI 的 `config.rollback-v9r-20261209.plist`、原 v9r/v9s 包，本目录 `rollback-v9r.kext`、`rollback-v9s.kext` 均完整保留。系统若无法启动，可从可用恢复环境将该 v9r 配置恢复为 `EFI/OC/config.plist`；不要合并启用多个 NootedGreen。原 v17 基线及其回退材料未被覆盖。
