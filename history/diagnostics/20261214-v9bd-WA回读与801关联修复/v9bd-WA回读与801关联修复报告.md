# ASUS K3502ZA｜v9bd WA 写后回读与 801 重置恢复关联修复报告

日期：2026-12-14  
当前运行基线：`kernel-v9bc`（`BE82D66A-1FD6-3D10-8731-E5B1FBA61479`，启动会话 `B60C9C9B-7B60-4BC0-92D1-78B3B4BC4146`，标记 `v9bc-vdboxwa-postcb-ambdiag`）  
候选版本：`kernel-v9bd`（`NootedGreenK3502ZAV9bdFullFix.kext`，UUID `3F42A00A-14B1-3261-A523-29871E690945`，SHA256 `d5602c1f5559d7dc42b28b3da8ecf21a12ad1318e7a83eb5fe3660cfe4e1e326`，构建标记 `v9bd-wa-readback-801seq`）  
工作目录：`07-增量诊断/20261214-v9bd-WA回读与801关联修复`  
用户态组件：六项用户态动态库相对 `v9bc` 保持零改动并沿用版本清单锁定的 SHA256（`libv9mtlinitfix v4.17`、`libxedrv v24`、`libv9hdr10sync v4.6`、`libv9av1_autoload v6`、`libv9h264enc v3`、`libv9hevcenc v4`）。

---

## 一、针对第 21 轮独立复核（P1）的问题拆解与确认根因

依据 [v9bc独立复核报告.md](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/21-v9bc独立复核-20261214/v9bc独立复核报告.md) 第五节，针对 **P1｜启动规避项 B9、B12 写后回读不符；实际 801 恢复未触发**，结合 `kernel-v9bc` 源码审计与实测 IORegistry 遥测，确认以下四项根因：

1. **B9（`0x9424` `GEN7_MISCCPCTL`）平台固件锁定与“写后失配”语义混淆**：
   - 第 21 轮实测启动遥测显示 `xe-wa-boot-9424-pre = -2`、`xe-wa-boot-9424-post = -2`（按 32 位均为 `0xfffffffe`），在已确认 `FORCEWAKE_GT` ACK（`0x0f`）下写入清零 bit 1（DOP 时钟门控相关规避项 `Wa_14015795083`）仍原值回读。
   - 在部分 ADL-P/Gen12 平台上，`0x9424` 由 BIOS/固件在早期初始化后锁定（Linux `i915` 上游亦对此类固件锁定路径跳过 CI 回读断言）。原 `v9bc` 将“写前后完全相同且非 `0xffffffff` 的寄存器保持锁定值”直接归类为通用 `Unverifiable(5)`，无法区分硬件/固件只读锁定与写入丢失或 Forcewake 失效。
2. **B12（`0x7304` `GEN11_COMMON_SLICE_CHICKEN3`）缺少原始前后回读与 MCR 选择器现场**：
   - `v9bc` 在启动遥测中仅记录 B12 的 `reasons = 5`（不可验证），未向 IORegistry 暴露 `reg7304Pre` 与 `MCR` 选择器 `0xFDC` 读值，导致离线和重启后无法审计写前初始位状态及组播/多片寄存器寻址上下文。
3. **启动阶段（Boot）与重置恢复阶段（ResetRecovery）未按阶段隔离且恢复路径缺少真实 FW ACK 获取**：
   - `v9bc` 的 `WaGroupReport` 未显式携带阶段标识与调用计数；且在重置恢复函数 `xeRecReapplyAdlpRenderWa` 中，直接按全位已确认方式构造 ACK 掩码，而未实际向 Render / GT / fuse-gated VDBOX0/2 请求 Forcewake ACK。
4. **801 重置后任务完成跟踪（`gDiag801`）缺少重置序号与上下文 ID（`ctxId`）绑定**：
   - `v9bc` 仅通过布尔待完成标记消费后续 `RCS ActiveToIdle` 事件，并将 `post-work-ok` 与 `801-post-cb-ok`、通用 RCS 重置与 Signature `801` 重置的完成延迟混用同一字段，存在迟到事件误消费、上下文失配以及无新任务提交时原工作完成与新提交完成无法区分的风险；同时 `v9bc` 未在实际硬件触发自然 `801` 事件，因此实机 `801` 恢复闭环仍须等待真实事件或冷启/长用检验。

---

## 二、v9bd 核心修复方案与源码改动

改动源码补丁见 [v9bc-to-v9bd.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/v9bc-to-v9bd.diff)，仅涉及以下三个内核头文件/源文件及构建脚本：

| 文件 | 修复内容 |
|---|---|
| [ASUSAdlpRenderWaRestore.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/source/ASUSAdlpRenderWaRestore.hpp) | 新增 `Stage::{None=0, Boot=1, ResetRecovery=2}` 与 `TargetReason::FirmwareLocked=8`；在 `WaGroupReport` 中补齐 `firmwareLockedMask`、`cgTargetCount=2u`、`reg9550Pre`、`reg7304Pre`、`mcrSelector`、`stage`、`applyCount`。对 B9 与 B12 均保持单次精准写入（禁止盲目重复空写）：当 B9 `miscPost == miscPre != 0xffffffff` 且目标 bit 仍为 1 时明确记为 `FirmwareLocked (8)`；B12 如实采样并公开 `0xFDC` MCR 选择器及 `reg7304Pre/Post`。 |
| [ASUSRcsResetWa.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/source/ASUSRcsResetWa.hpp) | 升级诊断结构至 `kVersion = 5u`（`sizeof(Diag801Record) == 224`）：新增 `AwaitState::{Idle, AwaitingSubmit, AwaitingCompletion}`、`ResetKind::{None, GenericRcs, Signature801}`、`CompletionSource::{None, ResubmittedCtx, FirstNewSubmitCtx}`；追踪 `resetSeq`、`expectedCtxId`、`lastCompletedResetSeq`、`last801CompletedResetSeq`、`sig801OrigWorkCompletedCount`、`genericPostCbSupersededCount`、`sig801PostCbSupersededCount`、`lateEventIgnoredCount`、`ctxMismatchIgnoredCount`、`lastGenericPostCbLatencyUs`、`last801PostCbLatencyUs`；新增 `armPostResetTracker`、`onRcsPostResetSubmit`、`onRcsCsbComplete`。 |
| [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/source/kern_gen11.cpp) | 构建标记更新为 `v9bd-wa-readback-801seq`，801 诊断版本标签更新为 `asus-rcs-801-diag-v5`；补齐原子状态锁 `gRec801Lock` 与影子镜像；新增 `xeRecReadActiveRcsCtxId`，并在 `xeRecResubmitPendingIfDropped(..., outCtxId)`、`xeCs5Submit` 与 `xeCsbA2I` 按状态机推进；启动 WA 调用传 `Stage::Boot`，重置恢复 `xeRecReapplyAdlpRenderWa` 改为实际获取 Render / GT / fuse-gated VDBOX0/2 FW ACK 并传 `Stage::ResetRecovery`；扩展 `lastDiagVals[320]` 发布全部 `xe-wa-boot-*`、`xe-wa-rec-*` 与 `xe-rec-*` 属性（当前发布 `pub32_count = 234 < 320`）。 |
| [build.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/build.py) | 更新候选输出名称为 `NootedGreenK3502ZAV9bdFullFix.kext`，校验 60 个源文件清单无漂移。 |

---

## 三、新增与更新的遥测键映射

离线二进制审计 [offline-binary-audit.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/offline-binary-audit.json) 确认全部 74 个关键字符串及标签已编入目标 Mach-O（`pub32_count = 234`，`last_diag_vals_capacity = 320`）：

1. **启动阶段 WA 遥测（`xe-wa-boot-*`）**：
   - 阶段与次数：`xe-wa-boot-stage`（正常应为 `1`）、`xe-wa-boot-count`、`xe-wa-boot-cg-target-count`（固定 `2` 对应 VCS0/VCS2）。
   - 锁定与回读上下文：`xe-wa-boot-fw-locked`、`xe-wa-boot-9424-pre/post`、`xe-wa-boot-9550-pre/post`、`xe-wa-boot-7304-pre/post`、`xe-wa-boot-mcr-sel`、`xe-wa-boot-vdbox-fuse`、`xe-wa-boot-fw-ack-mask`、`xe-wa-boot-cg-banks`、`xe-wa-boot-cg0/1/2-post`、`xe-wa-boot-reasons`。
2. **重置恢复阶段 WA 遥测（`xe-wa-rec-*`）**：
   - `xe-wa-rec-stage`（未发生重置时应为 `0`，重置恢复执行后为 `2`）、`xe-wa-rec-count`、`xe-wa-rec-fw-locked`、`xe-wa-rec-cg-target-count`、`xe-wa-rec-7304-pre/post`、`xe-wa-rec-mcr-sel`、`xe-wa-rec-reasons`。
3. **801 / 通用重置完成序列跟踪（`xe-rec-*`）**：
   - 状态与绑定：`xe-rec-post-cb-reset-seq`、`xe-rec-post-cb-await-state`（健康稳态下应为 `0`）、`xe-rec-post-cb-await-kind`、`xe-rec-post-cb-expected-ctx`。
   - 分类完成与延迟：`xe-rec-rcs-post-cb-ok`、`xe-rec-rcs-post-cb-latency-us`、`xe-rec-801-post-cb-ok`、`xe-rec-801-orig-work-cb-ok`、`xe-rec-801-post-cb-latency-us`、`xe-rec-rcs-last-completed-seq`、`xe-rec-801-last-completed-seq`。
   - 竞争与异常隔离计数：`xe-rec-post-cb-superseded`、`xe-rec-801-post-cb-superseded`、`xe-rec-post-cb-late-ignored`、`xe-rec-post-cb-ctx-mismatch`。

---

## 四、本轮已完成的离线、宿主机与隔离沙箱验证（严格区分验证范围）

**边界声明**：当前主机仍运行于 `kernel-v9bc`（`B60C9C9B-7B60-4BC0-92D1-78B3B4BC4146`），未向 `/` 或真实 EFI 写入 `v9bd`，未主动触发重启、睡眠或关机，亦未人工注入或捕获实机自然 `801` 事件。以下结论仅代表 **静态构建 + ASan/UBSan 宿主机仿真 + 离线二进制审计 + 隔离沙箱部署演练 + 双模式严格门槛单测**。

| 验证类别 | 执行程序 / 清单 | 实测结果 | 证据文件 |
|---|---|---|---|
| 内核构建与差异 | `kernel-v9bd/build.py` | 退出码 `0`；`module_uuid=3F42A00A-14B1-3261-A523-29871E690945`；`sha256=d5602c1f5559d7dc42b28b3da8ecf21a12ad1318e7a83eb5fe3660cfe4e1e326`；60 个源码一致 | [offline-binary-audit.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/kernel-v9bd/offline-binary-audit.json) |
| 宿主机 ASan+UBSan 与离线二进制审计 | `kernel-v9bd/verify_v9bd_host.py` | **15/15 套件全通过**（含新增 `wa_boot_vs_reset_separation_and_b9_b12_readbacks` 与 `rcs_801_event_sequence_state_machine`）；74 项必选字符串全匹配；无旧版 `v9bc`/`v9bb` 残留标签；保留 v24 关机与全部既有修复 | [verify_v9bd_host.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/evidence/kernel-v9bd/verify_v9bd_host.json) |
| 隔离部署与回滚故障注入 | `deploy/test_deploy_v9bd.py` | **10/10 全通过**（覆盖 `v24 -> v9bd`、`v9bc -> v9bd` 幂等重装、从 `v9ba`/`v9bc` 回滚 `prev`、同名改包零间隙桥接、4 类故障自动恢复、`RECOVERY_PENDING` 封锁与 `resume-tx`、`v9bc->v9bb->v9ba->v9av->v24` 全回滚矩阵与故障恢复、伪造包拒收、P2-01 分类去重） | [test_deploy_v9bd.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/evidence/deploy-sandbox/test_deploy_v9bd.json) |
| 严格门槛双模式单测（`-O` 无差异） | `tests/test_verify_v9bd_strict.py` | **`python3` (optimize=0) 与 `python3 -O` (optimize=1) 均为 16/16 全通过且用例输出完全一致**；实测严格拒绝 `post_reboot_v9bc.json`（退出码 `1`，指出缺少 `v9bd` WA/801 遥测） | [test_verify_v9bd_strict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/evidence/strict-gate/test_verify_v9bd_strict.json) · [test_verify_v9bd_strict_opt.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/evidence/strict-gate/test_verify_v9bd_strict_opt.json) |
| 重启后统一验收入口工具 | `deploy/verify_v9bd_post_reboot.py` | `py_compile` 与 `--help` 通过；固定 `V9MTL_STATS_PATH`、禁用 `DYLD_*`/`FORCE`、拦截 `v9bc` 会话 `B60C9C9B-7B60-4BC0-92D1-78B3B4BC4146`、前置/Part A/A-extra 失败即落盘退出、传递 `expected_build_tag=v9bd-wa-readback-801seq` | [verify_v9bd_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/verify_v9bd_post_reboot.py) |
| 历史基线与证据零漂移核验 | 只读 `shasum -a 256 -c` 跨 5 份清单 | **526/526 全通过**：`01-当前已验证基线` `293/293`、`21-v9bc独立复核` `46/46`、`v9bc 修复包` `154/154`、`v9bc 部署后` `4/4`、`v9bc 重启后验收` `29/29` | [historical_zero_drift.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/evidence/historical_zero_drift.json) |
| 候选依赖解析与当前实时状态 | `deploy_v9bd.resolve_candidate_specs()` & `deploy_v9bd.py status` | 6 项用户态 SHA256 与 `manifest.json` 严格一致并通过 `codesign`；当前实时 `/` 六库均为预期校验和 | [manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/manifest.json) |

---

## 五、问题状态汇总表

| 编号 | 优先级 | 原始问题 | 确认根因 | 修复方案 | 修改文件 | 修复前数据 | 修复后数据 | 验收状态 | 遗留风险 |
|---|---|---|---|---|---|---|---|---|---|
| R21-P1-WA | P1 | 第 21 轮指出 B9(`0x9424`)、B12(`0x7304`) 写后回读不符，缺少 `7304` 原始前后值及启动/恢复阶段分离 | `0x9424` 在本机固件早期即锁定导致按通用 `Unverifiable(5)` 误报；`0x7304` 未输出 `reg7304Pre` 与 `0xFDC` MCR 选择器；`xeRecReapplyAdlpRenderWa` 未真实请求 FW ACK 且无阶段/次数分离 | 新增 `Stage::Boot/ResetRecovery` 与 `TargetReason::FirmwareLocked(8)`；补全 `reg7304Pre/Post`、`mcrSelector`、`cgTargetCount=2` 及独立 `xe-wa-boot-*`/`xe-wa-rec-*` 遥测；恢复路径改为真实请求 Render/GT/VDBOX FW ACK | `ASUSAdlpRenderWaRestore.hpp`, `kern_gen11.cpp` | `v9bc` 实机 `9424-pre/post=-2` 记 `reasons=0x115115`（B9/B12=5），无 `7304-pre/post` 与 `mcr-sel`，无 `Boot/Reset` 分离 | 宿主机 ASan+UBSan `wa_boot_vs_reset_separation_and_b9_b12_readbacks` 与 `adlp_render_wa_restore_v4_fw_fuse` PASS；离线二进制确认全部 `xe-wa-boot-*`/`xe-wa-rec-*` 字符串（`pub32=234/320`） | 已修复，待重启验证 | B12 在实际硬件冷启后之 `reg7304Pre/Post` 与 `mcrSel` 实测值仍须重启 `v9bd` 后实机读取；重置恢复 WA 路径须在真实重置时确认 |
| R21-P1-801 | P1 | 第 21 轮指出 801 恢复按简单布尔完成标记消费，未关联任务身份与重置序号，混用延迟且实际 801 未触发 | `gDiag801` 仅靠单布尔完成态，无 `resetSeq`/`ctxId` 关联，未区分原工作完成与新提交完成，亦未区分通用 RCS 与 `801` 重置延迟 | 升级 `ASUSRcsResetWa` 至 v5：增加 `AwaitState` 状态机、`ResetKind`、`CompletionSource`、`resetSeq`/`expectedCtxId` 绑定及 `xe-rec-rcs-last-completed-seq`/`xe-rec-801-last-completed-seq`、`xe-rec-801-orig-work-cb-ok`、迟到/失配/覆盖隔离计数 | `ASUSRcsResetWa.hpp`, `kern_gen11.cpp` | `v9bc` 实机 `xe-rec-801-seen=0`（未触发自然 801），源码混用 `801-post-cb-ok` 与 `post-work-ok` 且无序号/上下文校验 | 宿主机 ASan+UBSan `rcs_801_event_sequence_state_machine` PASS（覆盖连续重置、无新任务原工作完成、上下文失配、迟到事件）；`asus-rcs-801-diag-v5` 已编入内核 | 已修复，待重启验证 | 宿主机时序仿真已闭环，但实机自然 `Signature 801` 触发及唤醒恢复端到端验证仍须实际硬件长期运行/自然事件核实 |
| R21-P1-GATE | P1 | 第 21 轮指出验收入口脚本与部署入口参数不匹配、缺少汇总下明细校验、失败不中止且 `post_reboot` 未强制 `v9bd` 遥测 | `verify_v9bc_post_reboot` 曾传未支持参数且 `verify_v9bc_strict` 对 `v9bd` 阶段/序列遥测无强约束 | 统一 `deploy_v9bd.cmd_verify_post_reboot(expected_build_tag=...)`、`verify_v9bd_post_reboot.py` 失败即停并完整采集 `v9bd` 遥测，`verify_v9bd_strict.py` 强制校验启动/重置分离及序列健壮性 | `deploy_v9bd.py`, `verify_v9bd_strict.py`, `verify_v9bd_post_reboot.py` | 第 21 轮发现 9 项离线漏洞变体可通过旧判定器，随包入口与实跑脚本存在差异 | 沙箱部署/回滚 `10/10` PASS；严格门禁正常与 `-O` 双模式 `16/16` PASS 且输出完全一致；实测拒绝 `post_reboot_v9bc.json` | 已修复，待重启验证 | `verify_v9bd_post_reboot.py` 已完成语法/参数与依赖解析自检，实机全流程待授权部署并重启进入 `v9bd` 后首次执行 |

---

## 六、安装部署、回滚与重启后验收命令（尚未执行）

**当前状态**：尚未对 `/` 或真实 EFI 执行部署；待用户明确授权后方可按以下顺序执行：

### 1. 挂载 EFI 并部署 `v9bd`
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/deploy_v9bd.py" apply --live
```

### 2. 重启进入 `v9bd` 后执行独立验收（含 Mounted EFI 检查）
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/verify_v9bd_post_reboot.py"
```
若已只读或手动挂载 EFI，可通过 `--efi-oc /Volumes/EFI/EFI/OC` 同时核验实盘 EFI 状态；验收完成后应重点检查产出回执中的：
- `xe-wa-boot-stage == 1`、`xe-wa-boot-fw-locked`、`xe-wa-boot-9424-pre/post`、`xe-wa-boot-7304-pre/post`、`xe-wa-boot-mcr-sel`
- `xe-wa-rec-stage == 0`、`xe-wa-rec-count == 0`（正常启动未重置时）与 `xe-rec-post-cb-await-state == 0`
- 仍须单独人工记录：正常菜单关机后冷启验证、短睡唤醒验证（记录唤醒次数与无花屏恢复）以及后续自然运行中是否出现 `801` 事件与 `xe-rec-801-*` 计数变化。

### 3. 三级回滚命令
- 恢复上一可启动版本（`v9bc`）：
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/deploy_v9bd.py" rollback-prev --live
```
- 指定恢复 `v9bc`：
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/deploy_v9bd.py" rollback-v9bc --live
```
- 恢复整机原始 `v24` 基线：
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/deploy_v9bd.py" rollback-v24 --live
```
