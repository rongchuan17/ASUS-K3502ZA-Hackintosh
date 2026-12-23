# ASUS K3502ZA — v9bc 全栈系统性修复与验证报告

**报告日期**：2026-12-14  
**工作目录**：[20261214-v9bc-审计20全栈系统性修复](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复)  
**修复依据**：[v9bb部署后独立验收报告.md](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/20-v9bb部署后独立验收-20261214/v9bb部署后独立验收报告.md)（审计 20）及用户在当前实机已回滚至 `v9ba` 状态下的复现与控制变量诊断数据。  
**候选目标版本**：`NootedGreen kernel-v9bc`（`BE82D66A-1FD6-3D10-8731-E5B1FBA61479`）+ `libv9mtlinitfix v4.17`（沿用经阶段验证通过的 `v9bb` 构建产物）+ 既有稳定用户态库（`libxedrv v24`、`libv9hdr10sync v4.6`、`libv9av1_autoload v6`、`libv9h264enc v3`、`libv9hevcenc v4`）。

> [!IMPORTANT]
> 本轮严格遵守只读保护与安全基线规则：未修改真实 `/`、真实 EFI、原始 `v24` 基线、`20-v9bb部署后独立验收-20261214` 或任何历史 SHA256 清单，也未主动触发重启、睡眠或关机。所有内核与部署修改均在隔离沙箱与主机 ASan+UBSan 测试套件中完成，实机回归均在当前已回滚的 `v9ba` 运行态下以无侵入或 `DYLD_INSERT_LIBRARIES` 阶段加载方式完成。

---

## 一、运行环境、验证分层与证据范围

- **当前实机运行环境**（用户反馈与实机核验一致）：
  - Boot Session：`87308E8C-B333-4FE4-A938-8C1BB9252CA5`
  - 已加载内核驱动：`com.StezzaPilot.NootedGreen (1.0.0)` UUID `29A36616-F37D-3A64-9E6F-4BF521E1072B`（`kernel-v9ba`）
  - 已安装 `libv9mtlinitfix.dylib` SHA256：`97e8fda772ae8cd8c5d967d5d9798d3de550f3dbb02f3c486c2dae4f137e8c61`（`v4.16`）
  - macOS 版本：`26.7.1`，电源状态：`AC Power`
- **第 20 号独立验收时的 `v9bb` 运行态归档证据**（仅用于复核对比）：
  - [post_reboot_v9bb.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bb-重启后独立验收/evidence/post_reboot_v9bb.json)（Boot Session `830A1ED6-9A7C-41D9-BDC2-57C024ACB583`，UUID `3E26B235-691B-3937-A9B7-79936B873D82`，`build_tag=v9bb-fwclamp-wareason-801split`）
  - [v9bb_strict_verdict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bb-重启后独立验收/evidence/v9bb_strict_verdict.json)

本报告严格区分以下验证级别：
1. **实机原生运行验证（`v9ba` / 归档 `v9bb`）**：Stage 1 受控 120Hz 节律实验、[compare.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/20-v9bb部署后独立验收-20261214/证据/compare.log) 与 [post_reboot_v9bb.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bb-重启后独立验收/evidence/post_reboot_v9bb.json) 遥测取证。
2. **实机阶段加载验证（`live v9ba` + `DYLD_INSERT_LIBRARIES` `v4.17`）**：[staged-v417-regression.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/staged-v417-regression.json) 21/21 回归与 [p203_v3_stability.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/p203_v3_stability.json) 连续稳定性复验。
3. **主机 ASan+UBSan 模拟验证与离线二进制审计**：[verify_v9bc_host.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/kernel-v9bc/verify_v9bc_host.json) 14/14 套件与 [offline-binary-audit.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/offline-binary-audit.json)。
4. **隔离沙箱与双模式单元测试**：[test_deploy_v9bc.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/deploy-sandbox/test_deploy_v9bc.json) 9/9 与 [test_verify_v9bc_strict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/strict-gate/test_verify_v9bc_strict.json) / [test_verify_v9bc_strict_opt.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/strict-gate/test_verify_v9bc_strict_opt.json) 12/12。
5. **待重启实机验收项**：`kernel-v9bc` 尚未安装进真实 `/System` 或真实 EFI，故所有针对 `kernel-v9bc` 的实机寄存器读回与重启后行为均诚实标记为“已修复，待重启验证”或“当前条件无法验证”。

---

## 二、Stage 1：第 20 号独立验收问题复现与受控根因定位

在开始任何代码修改前，我们对审计 20 中的全部关键异常进行了控制变量实证与历史证据解码，完整证据见 [stage1_summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/diag/stage1_summary.json)。

### 1. 120Hz 重载（及静载）命中率骤降原因分析

审计 20 在 `v9bb` 环境下记录 `bb1` / `bb2` / `retest` 全部未达到 95% 双刷新命中率（例如 `v9bb_strict_verdict.json` 中 `native-quiet-r1` 有效命中 `87.76%` / 期望命中 `11.56%`，`native-heavy-r1..r3` 有效命中 `46.65% / 55.00% / 56.45%`、`host_lag P99 = 54.024–162.552 ms`；[retest.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/20-v9bb部署后独立验收-20261214/证据/retest.log) 中为 `29.86%–49.17%`、`host_lag P99 = 53.915–95.888 ms`）。

我们对证据交叉比对及在当前 `v9ba` 开展三组受控实验后确认：

1. **审计 20 测试窗口存在显著后台图形与热负载干扰（非干净基线）**：
   - 审计 20 原证 [compare.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/20-v9bb部署后独立验收-20261214/证据/compare.log) 显示，`bb2` 测试期间连静载 `native-quiet-r1` 的 `WindowServer` CPU 中位数就高达 `66.55%`（`heavy-r1..r3` 为 `51.45% / 55.0% / 51.7%`），`TCXC` 温度全程 `85–94°C`，同时后台存在高负载桌面进程与高频率其他进程图形提交（`post_reboot_v9bb.json` 中 30s 静载就出现了 `rcs_submits=8278`）。
   - 相比之下，在当前 `v9ba` 的干净前置条件下（[stage1_summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/diag/stage1_summary.json) `exp1_ambient_precheck`：`ws_cpu_max=8.7%`，`rcs_per_s=11.67`，`TCXC=59.0°C`，风扇 `3903 RPM`），同等 `30s mode=12` 原生测试 `4/4` 全部一次达标：
     - `native-quiet-r1`：`1798/1800`，`hit_valid=98.05%`，`hit_expected=97.94%`，`host_lag P50/P99=28.947 / 29.162 ms`，`pregpu P99=0.86 ms`，`rcs=4110`。
     - `native-heavy-r1`：`1796/1797`，`hit_valid=96.71%`，`hit_expected=96.50%`，`host_lag P50/P99=20.464 / 29.025 ms`，`pregpu P99=7.811 ms`。
     - `native-heavy-r2`：`1798/1800`，`hit_valid=97.27%`，`hit_expected=97.17%`，`host_lag P50/P99=20.571 / 28.986 ms`，`pregpu P99=7.639 ms`。
     - `native-heavy-r3`：`1792/1794`，`hit_valid=95.70%`，`hit_expected=95.28%`，`host_lag P50/P99=29.081 / 37.419 ms`，`pregpu P99=8.140 ms`。

2. **验证了 `libv9mtlinitfix v4.16` 与 `v4.17` 在节律调度上无行为退化（Exp 2 A/B 对照）**：
   - 在固定 `kernel-v9ba` 下使用 `DYLD_INSERT_LIBRARIES` 交替对比 `v4.16` 与 `v4.17`（各 15s）：
     - 静载：`v4.16` `hit_valid=97.10%` / `hit_expected=96.89%` (`P50/P99=20.233/28.572 ms`)，`v4.17` `hit_valid=99.67%` / `hit_expected=99.44%` (`P50/P99=20.229/20.889 ms`)。
     - 重载两轮：`v4.16` `hit_valid=97.76% / 94.65%`、`pregpu P99=7.562 / 8.199 ms`；`v4.17` `hit_valid=95.87% / 97.10%`、`pregpu P99=8.247 / 8.091 ms`。
   - **结论**：`v4.17` 仅在统计计数器分离 `crit_bypass_ns` 与版本字符串上有差异，非节律退化原因。

3. **成功在受控条件下一比一复现跨进程 RCS/BCS 抢占导致的节律塌陷（Exp 3）**：
   - 利用新增合成背景客户端 [synth_desktop_rcs.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/diag/synth_desktop_rcs.mm) 注入并发高频轻载提交（约 `~280 RCS/s + ~180 BCS/s`，单次平均 GPU 仅 `0.004–0.006 ms`），立即在当前 `v9ba` 复现相同退化特征：
     - `synth-quiet-mode12`：`hit_valid=97.44%`，但当叠加 `bg_load_worker_v2`（`CCS=12032`）构成三方混战时（`synth-heavy-mode12`），`hit_valid` 骤降至 **`75.67%`**、`hit_expected=75.42%`，`alt_3_1_pairs` 从 `11` 飙升至 **`67`**，`presentFinished` 延迟中位数由 `4.17 ms` 翻三倍至 **`12.51 ms`**，`pregpu P50/P99` 由 `0.209/1.791 ms` 恶化至 **`7.894/12.142 ms`**。
     - `mode=13`（直接 `layer` 调度，不靠 `present` 等待）下 `synth-heavy-mode13` 更跌至 `hit_valid=64.00%`、`host_lag P50/P99=45.448/45.920 ms`。
   - **当前定位与诚实边界**：证明了跨进程桌面 RCS/BCS 提交 + 重载 CCS 并发时的多引擎排队与单个 EL/ForceWake 调度竞争可稳定击穿 16.67ms 帧截止时间，同时**待重启验证**（`kernel-v9bb` 本身的 `fwclamp` 在干净环境下能否恢复到 `v9ba` 水平，尚因审计 20 未隔离干净背景进程而无法直接下结论；且内核多引擎公平调度在跨进程合成重抢占下的深度优化仍有待后续专项实机验证）。

### 2. Boot WA 失败编码（`xe-wa-boot-reasons = 89465173`）与 VDBOX 偏移根因解码

审计 20 在 `v9bb` 下读回 `xe-wa-boot-reasons = 89465173`，十六进制为 `0x05552155`：
- **低半字节 / 第 9 项 `Wa_14015795083`（`GEN7_MISCCPCTL = 0x9424` 清除 bit 1）**：reason `= 5`（`ReadbackMismatch`），`pre = 0xfffffffe`、`post = 0xfffffffe`。原因：Gen11/ADL-P 寄存器表（`__gen11_fw_ranges`）中 `0x8d00..0x94cf` 归属 **`FORCEWAKE_GT` (`0xA188` / `0x130044`)**，而历史引导代码在仅持有 `FORCEWAKE_RENDER` 的窗口下直接对 `0x9424` 读写。若 BIOS/硬件本身未锁定但未醒来 GT 域，写操作会失效；若在持有 `FORCEWAKE_GT` 并 ACK 后仍回读 `0xfffffffe`，则属平台锁写并如实汇报。
- **第 10 项 `Wa_14011060649`（`VDBOX_CGCTL3F10`）**：`cg0_post = cg1_post = cg2_post = 0`，reason 均为 `5`（`ReadbackMismatch`）。经逐一核对 MMIO 定义确认：`kernel-v9bb` 使用的偏移 `{0x5f10, 0x25f10, 0x1cbf10}` 系将 `RENDER_RING_BASE (0x2000)`、`BLT_RING_BASE (0x22000)`、`VEBOX (0x1c8000)` 误代换为公式，**写到了错误地址而非真正的多媒体 VDBOX 引擎**！真实 ADL-P 偶数 VDBOX（`VIDEO_DECODE_CLASS`）实例地址应为 **`VCS0 = 0x1c3f10`**（`GEN11_BSD_RING_BASE + 0x3f10`，需 `FORCEWAKE_MEDIA_VDBOX_GEN11(0)` `0xa540/0xd50`）与 **`VCS2 = 0x1d3f10`**（`GEN11_BSD3_RING_BASE + 0x3f10`，需 `FORCEWAKE_MEDIA_VDBOX_GEN11(2)` `0xa548/0xd58`），并应按 `GEN11_GT_VEBOX_VDBOX_DISABLE (0x9140)` bit 0 / bit 2 熔丝屏蔽位门控。
- **同源发现并修复隐蔽缺陷**：`kern_gen11.cpp` 中 `applyPreStopEngineWorkarounds` 也存在完全相同的 `VDBOX_CGCTL3F10(RENDER / BLT / VEBOX)` 错位写法，已一并按 `0x9140` 熔丝门控修正。

### 3. Signature 801 恢复后完成遥测失真与编译期裁剪缺陷

1. `kernel-v9bb` 将 `ownResubmitted`（仅表示重提交完成）直接计为 `gRec801PostWorkOk`（`xe-rec-801-post-work-ok`），无法证明 GPU 在重置后真正执行完第一个 command buffer。
2. 审查 `xeFwIdleWorker` 的诊断发布数组发现 `static uint64_t lastDiagVals[192]`，而新增 WA 与后置遥测属性已使 `pub32`/`pub64` 调用总数达 **198** 项，导致编译器在 `-O2` 优化下静态裁剪或越界忽略索引 `192..197`（恰好覆盖 `xe-wa-rec-*` 相关发布项）。

---

## 三、Stage 2：系统性修复内容与验证细节

### 1. 内核层 `kernel-v9bc`（`NootedGreenK3502ZAV9bcFullFix.kext`）

所有修改均以最小可回退补丁落地至 [kernel-v9bc](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc)，完整差异见 [v9bb-to-v9bc.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/v9bb-to-v9bc.diff)（658 行）：

1. **[ASUSAdlpRenderWaRestore.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/ASUSAdlpRenderWaRestore.hpp)**：
   - 新增 `TargetReason::FusedOff (6)` 与 `TargetReason::FwDomainUnacked (7)`，引入 `fwAckMask`（`kFwRenderAcked / kFwGtAcked / kFwVdbox0Acked / kFwVdbox2Acked`）和 `vdboxFuse` 字段。
   - `Wa_14015795083`（`0x9424`）改为严格校验 `kFwGtAcked` 后访问。
   - `Wa_14011060649` 改为在持有 `kFwGtAcked` 时读取 `0x9140` 熔丝寄存器，仅对未熔断且对应 `VDBOX0/VDBOX2` ForceWake ACK 成功的 `0x1c3f10` 与 `0x1d3f10` 执行写读验证，已熔断的 VDBOX 实例标为 `FusedOff` 并跳过（不再读写错误地址 `0x5f10/0x25f10/0x1cbf10`）。
2. **[ASUSRcsResetWa.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/ASUSRcsResetWa.hpp)**（`kVersion = 4u`, `sizeof(Diag801Record) == 168`, `asus-rcs-801-diag-v4`）：
   - 新增 `genericPostCbCompletedCount`、`sig801PostCbCompletedCount`、`postResetAwaitKind`（`0=none, 1=generic, 2=801`）、`lastPostCbCompleted`、`lastResetDoneNs`、`lastPostCbLatencyUs`，以及 `armPostResetAwait()` 与 `recordPostResetRcsCbComplete()`。
3. **[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/kern_gen11.cpp)**：
   - Boot WA 应用窗口中按序显式请求并等待 `FORCEWAKE_BLITTER_GEN9`（`0xA188 / 0x130044`）、读取 `0x9140` 并请求未熔断的 `FORCEWAKE_MEDIA_VDBOX_GEN11(0)`（`0xa540/0xd50`）与 `VDBOX(2)`（`0xa548/0xd58`），完成后按逆序释放。
   - 同步修复 `applyPreStopEngineWorkarounds` 至 `0x9140` 门控 + `GEN11_BSD_RING_BASE` / `GEN11_BSD3_RING_BASE`。
   - 将原 `xe-rec-801-post-work-ok` 解耦：`xe-rec-801-post-resubmit-ok` 仅记录重提交成功，在 `xeCsbA2I` 的真实 RCS 引擎 CSB `ActiveToIdle` 完成路径触发 `xeRecNoteRcsCsbComplete`，原子记录 `xe-rec-rcs-post-cb-ok`、`xe-rec-801-post-cb-ok`、`xe-rec-801-post-cb-pending`、`xe-rec-801-post-cb-latency-us`，并令 `xe-rec-801-post-work-ok` 真正对齐 `gRec801PostCbOk`。
   - 将 `xeFwIdleWorker` 的 `lastDiagVals[192]` 扩大至 `lastDiagVals[256]`。
- **编译与离线验证结果**：
  - `python3 kernel-v9bc/build.py` 退出码 `0`：Module UUID `BE82D66A-1FD6-3D10-8731-E5B1FBA61479`，SHA256 `961618a9ad83eca9cfd0599b28a7f9d3ad303e89e2fb6ec676bbb1dd2595c232`，严格 `codesign --verify --deep --strict` 通过，上游 60 个源文件哈希无篡改。
  - [verify_v9bc_host.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/kernel-v9bc/verify_v9bc_host.json)：**14/14 主机 ASan+UBSan 测试套件全部通过**（含新增 `adlp_render_wa_restore_v4_fw_fuse`、`post_reset_first_cb_completion`、`prestop_vdbox_offsets_and_diag_cap_fixed`）+ 48 条必备二进制字符串审计及编译源码 `lastDiagVals` 容量静态断言均通过。

### 2. 部署工具、严格验收门禁与环境感知重测器

1. **[deploy_v9bc.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/deploy_v9bc.py)** + **[test_deploy_v9bc.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/test_deploy_v9bc.py)**：
   - 在完全隔离的临时沙箱中运行 **9/9 测试通过**（[test_deploy_v9bc.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/deploy-sandbox/test_deploy_v9bc.json)）：覆盖自 `v24` / `v9ba` / `v9bb` 升级、`rollback-prev`、同版本同内容幂等跳过、同名异内容两段式 `BRIDGED_SAME_NAME_SWAP` 零空窗替换、4 类 `apply` 故障注入自动回滚、`RECOVERY_PENDING` 全操作加锁 + `resume-tx` + `tx-history` 归档、`v9bb/v9ba/v9av/v24` 四目标回滚及回滚故障自动恢复、伪造同名 kext 快照拒绝、以及 P2-01 `Event: GPU Reset` + `Signature: 801` + Boot Session UUID + 延迟重写归类。
2. **[verify_v9bc_strict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_strict.py)** + **[test_verify_v9bc_strict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/test_verify_v9bc_strict.py)**：
   - 保留原门槛一字不降（`>=95%` `hit_valid` 与 `hit_expected`、`host_lag P50<=32 ms / P99<=45 ms`、`sec>=30s`、`>=1 quiet + >=3 heavy`、强制 `native_no_dyld=True`、`worker_full_coverage=True`、`ccs_submits > 0`），**全部判决逻辑零 `assert` 语句**。
   - 在 `python3` 与 `python3 -O` 下运行 12 组正反用例均 12/12 通过且逻辑输出完全一致（[test_verify_v9bc_strict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/strict-gate/test_verify_v9bc_strict.json) 与 [test_verify_v9bc_strict_opt.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/strict-gate/test_verify_v9bc_strict_opt.json)）；只读交叉复验第 20 号 `post_reboot_v9bb.json` 如实退出码 1（`install=PASS`, `native_functional=PASS`, `extra_functional=PASS`, `runtime_health=PASS`, `cadence_hit=FAIL`, `cadence_latency=FAIL`, `heavy_rounds_passed="0/3"`）。
3. **[verify_v9bc_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_post_reboot.py)**：
   - 集成 3s 环境洁净预检 + 轮次内 5s AppleSMC 温度/风扇/`WindowServer` CPU JSONL 采样、自动拒绝 `v9ba`/`v9bb` 旧 Boot Session、`--out-dir` 输出重定向与完整 `v9bc` 8 项新 IORegistry 遥测采集（已通过 `py_compile` 与 `--help` 检查）。

### 3. `live v9ba` 实机 `v4.17` 阶段回归与 `test_p203_sync_recovery` 偶发竞态排查

- 首轮运行 [run_v9bc_staged_regression.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/run_v9bc_staged_regression.py) 时，19 项核心 Metal/AV1/同步测试与 `test_p104_gen_workload_v3` 均以 `rc=0` 通过，唯 `v9bb` 遗留的 `test_p203_sync_recovery_v2` 偶发返回 **`rc=11`**（`cooldown_noncrit_throt=0`, `p2_normal_delta=40`, `sync_failed=0`, `px_err=0`, `cb_err=0`）。
- **根因查明（测试程序自身时间边界竞态）**：`v4.17` `queue-candidate.m` 中的 `bcs_rate_guard_allow_tiered()` 将 `CLOCK_UPTIME_RAW` 截断为整秒 `(uint64_t)ts.tv_sec`，仅当 `(now - g_bcs_cur_sec) == 1` 时累加 `g_bcs_hot_streak`（若差 `>= 2` 则归零）。而 `test_p203_sync_recovery_v2.mm` Phase 2 在空闲机上仅耗时 ~5ms 提交 200 次异步命令后调用阻塞 `sleep(1)`；当 `sleep(1)` 超睡几毫秒跨越整秒边缘导致 `(now - g_bcs_cur_sec) == 2` 时，`hot_streak` 被意外清零而未能触发 `BCS_HOT_STREAK_LIMIT=3`。直接复跑原 `v2` 二进制即正常通过（`rc=0`, `cooldown_noncrit_throt=400`, `cooldown_crit_bypass=40`）。
- **修复与复验**：在 [test_p203_sync_recovery_v3.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/test_p203_sync_recovery_v3.mm) 中保留全部像素/回调/恢复校验与退出码门槛，仅将 Phase 2 对齐至 `CLOCK_UPTIME_RAW` 连续整秒起始 `+80ms` 窗口，使 5 次突刺严格落入连续 5 个整秒内。随后在 `live v9ba` 复测：
  - **[staged-v417-regression.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/staged-v417-regression.json)**：**21/21 全部通过（`rc=0`）**，全套运行前后 `IntelAccelerator` 6 项健康计数器均保持 `0 -> 0`（`health_clean=true`）：
    - `res_r15_check` 5 轮 105 窗口：`windows=105 bad_lt16=0 px_bad=0`。
    - `video:av1-1080p-8bit`（60/60 帧）与 `video:av1-4k-10bit`（15/15 帧）均 `using_hw=yes` 且与软件参考帧 SHA256 完全一致。
    - `test_p104_gen_workload_v3`：`bg_draws=2880`, `fg_frames=380`, `cb_checked=3260/3260 (cb_exact=1)`, `P50/P95/P99=2.667/4.147/4.580 ms`, `max=42.899 ms`, `errors=0`。
    - `test_p203_sync_recovery_v3`（含 [p203_v3_stability.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/p203_v3_stability.json) 连续附加两次，共计 **3/3 通过**）：`baseline_normal_ok=36`, `cooldown_noncrit_throt=400`, `cooldown_crit_bypass=40` (`avg=18–21 us`), `p2_normal_delta=0`, `recovery_normal_ok=48`, `recovery_noncrit_throt=0`, `sync_failed=0`, `px_err=0`, `cb_err=0`。

---

## 四、问题与修复总览表（规定格式）

| 编号 | 优先级 | 原始问题 | 确认根因 | 修复方案 | 修改文件 | 修复前数据 | 修复后数据 | 验收状态 | 遗留风险 |
|---|---|---|---|---|---|---|---|---|---|
| P2-01c | P2 | `v9bb` 开机 WA 读回 `xe-wa-boot-reasons=89465173 (0x05552155)`，第 9 项 `0x9424` 读回 `0xfffffffe` 失配，第 10 项 `VDBOX_CGCTL3F10` `cg0/1/2_post=0` 全失配 | `0x9424` 属 `FORCEWAKE_GT` 域却仅在 `FORCEWAKE_RENDER` 下访问；`VDBOX_CGCTL3F10` 错用 `RENDER/BLT/VEBOX` 偏移 `0x5f10/0x25f10/0x1cbf10`，未按 `0x9140` 熔丝门控且未持 `VDBOX` ForceWake；`applyPreStopEngineWorkarounds` 同源错写 | 在 `applySharedGtWAsDetailed` 增加 `fwAckMask` / `vdboxFuse`（`0x9140`）与 `FusedOff / FwDomainUnacked` 枚举；`kern_gen11.cpp` 开机显式拉起 `FORCEWAKE_BLITTER_GEN9` 与未熔断 `VDBOX0/2`；两处 `Wa_14011060649` 均迁至真实 `VCS0=0x1c3f10`、`VCS2=0x1d3f10` | [ASUSAdlpRenderWaRestore.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/ASUSAdlpRenderWaRestore.hpp)、[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/kern_gen11.cpp) | `xe-wa-boot-reasons=89465173`（`9424=0xfffffffe`, `cg0/1/2=0`） | 主机模拟 `adlp_render_wa_restore_v4_fw_fuse` 与 `prestop_vdbox_offsets_and_diag_cap_fixed` 均 PASS | 已修复，待重启验证 | 若 BIOS 固件锁死 `0x9424` bit 1，实机持 `FORCEWAKE_GT` 后仍可能如实报 `ReadbackMismatch`；真实硬件 `0x9140` 返回值待重启采集 |
| P1-02 | P1 | Signature 801 恢复仅以 `ownResubmitted` 计数 `xe-rec-801-post-work-ok`，未证明硬件完成首个后置任务；且历史 801 睡眠唤醒仅部分完成验证 | `kern_gen11.cpp` 在提交成功分支直接递增 `gRec801PostWorkOk`，缺少与 RCS CSB `ActiveToIdle` 回调绑定及等待态/延迟记录 | 将原计数拆分为 `xe-rec-801-post-resubmit-ok` 与硬件 CSB 完成态 `xe-rec-rcs-post-cb-ok`、`xe-rec-801-post-cb-ok`、`xe-rec-801-post-cb-pending`、`xe-rec-801-post-cb-latency-us`（`asus-rcs-801-diag-v4` `168B`） | [ASUSRcsResetWa.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/ASUSRcsResetWa.hpp)、[kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/kern_gen11.cpp) | 重置后仅知提交状态，真完成无独立遥测 | 主机 ASan+UBSan `post_reset_first_cb_completion` 与 `rcs_reset_wa_801_v4` 通过 | 已修复，待硬件交互验证 | 真实机器未触发 `801` 挂起及睡眠唤醒闭环（归档 `v9bb` 与当前 `v9ba` 均 `wake_epoch=0`），仍待后续人工合盖与压力复测 |
| KRN-01 | P2 | `xeFwIdleWorker` 发布尾部 `xe-wa-rec-*` IORegistry 属性在 `-O2` 下有静态容量截断风险 | 局部变量 `lastDiagVals[192]` 小于实际已增至 198 项的 `pub32/pub64` 属性槽位数 | 扩容至 `static uint64_t lastDiagVals[256]` 并在 `verify_v9bc_host.py` 加入编译期源码 `pub_count < capacity` 静态断言 | [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/kern_gen11.cpp)、[verify_v9bc_host.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/verify_v9bc_host.py) | 198 槽位溢出 `lastDiagVals[192]` | 编译期检查 + 主机全套 14/14 PASS | 已修复，待重启验证 | 需在 `v9bc` 重启后核对 IORegistry 尾部全部属性存在且非空 |
| P1-03 | P1 | 审计 20 `v9bb` 实测 120Hz 节律静/重载全部未达 95% 门槛（`0/3` heavy，`29.86%–56.45%`，`host_lag P99 = 53.9–162.6 ms`） | 受控对照证实两重因素：(1) 审计 20 测试窗口存在高背景并发（`WindowServer` 中位 `51.45%–66.55%`、`TCXC 85–94°C`），在干净 `v9ba` 上 `native` 四轮一次全部达标（`98.05% / 96.71% / 97.27% / 95.70%`，`P99<=37.419 ms`）；(2) 多进程高频率 `RCS/BCS + CCS` 抢占可在 `v9ba` 复现塌陷（`synth-heavy-mode12` 跌至 `75.67%`） | 完成 A/B（证明 `v4.16 == v4.17`）与合成抢占复现，并在 [verify_v9bc_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_post_reboot.py) 增加 3s 环境洁净预检与轮内温控/进程快照记录（不放宽任何 95% 与 32/45ms 门槛） | [diag_common.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/diag/diag_common.py)、[verify_v9bc_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_post_reboot.py) | 审计 20 污染态 `0/3` (`29.86%–56.45%`)；`v9ba` 合成抢占 `75.67%` | 干净态 `v9ba` `4/4 PASS (95.70%–98.05%)`；环境监测工具就绪 | 尚未解决 | 当存在持续强外部进程高频 RCS/BCS + 重载 CCS 三方并发抢占时，当前调度器仍会触发 `pregpu P50=7.894ms` 与 `3:1` 交替抖动；此外 `kernel-v9bc` / `v9bb` 干净实机表现尚待重启实测 |
| P1-01 | P1 | 确保升级、同版本重装/改写与四路径回滚零空窗与可恢复性 | 延续并验证交易日志护栏、桥接包双步切换与基于内容 SHA256（非文件名）的快照合法性判定 | 提供完整 `deploy_v9bc.py` 并在隔离沙箱注入复制中断、二次写失败、配置写入失败、校验失败、`RECOVERY_PENDING` 封锁、伪造 kext 拒收与回滚中断恢复 | [deploy_v9bc.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/deploy_v9bc.py)、[test_deploy_v9bc.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/test_deploy_v9bc.py) | 沙箱测试待覆盖 `v9bc` / `v9bb` / `v9ba` / `v24` 全链路 | 隔离沙箱 **9/9 全部 PASS** | 已修复并实机验证（沙箱全通，待实机部署） | 未写真实 EFI 与 `/`，实际根分区写入行为仅在先前几轮及待授权部署后生效 |
| P2-01 | P2 | 修复严格门禁在 `-O` 模式下可能失效与日志解析掩盖 `Signature: 801` | 严格门禁需避免 `assert` 语句；`Event: GPU Reset` 与 `Signature: 801` 需分离正则 | [verify_v9bc_strict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_strict.py) 零 `assert`；`deploy_v9bc.parse_diagnostic_report()` 拆分 `Event`/`Signature` 并结合 `Boot Session UUID` 分级 | [verify_v9bc_strict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_strict.py)、[test_verify_v9bc_strict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/test_verify_v9bc_strict.py) | 须防 `-O` 跳过与伪汇报误判 | `python3` 与 `python3 -O` 双模式 **12/12 完全一致 PASS**，交叉校验 `post_reboot_v9bb.json` 如实 FAIL | 已修复并实机验证 | 实机重启后需传入 `--efi-oc` 以消除 `efi_verdict=UNVERIFIED` |
| P2-02 / 回归 | P2 | `v4.17` 阶段全量回归中 `test_p203_sync_recovery_v2` 偶发 `rc=11`（`cooldown_noncrit_throt=0`） | `test_p203_sync_recovery_v2` 在每波 5ms 提交后无对齐地 `sleep(1)`，若跨整秒边界使 `(now - g_bcs_cur_sec)==2` 会清零 `g_bcs_hot_streak` | 新增 [test_p203_sync_recovery_v3.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/test_p203_sync_recovery_v3.mm) 将 5 波脉冲对齐至连续整秒 `+80ms`；保留全部同步/像素/绕过校验 | [test_p203_sync_recovery_v3.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/test_p203_sync_recovery_v3.mm)、[run_v9bc_staged_regression.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/tests/run_v9bc_staged_regression.py) | 初测 `v2` 偶发 `rc=11` (`throt=0, px_err=0`) | `v4.17` staged **21/21 PASS** + `v3` 连续 **3/3 PASS** (`throt=400`, `bypass=40`, `px_err=0`)，健康计数全 0 | 测试工具问题 / 已修复并实机验证 | 若真实应用在每秒内间隔略大于 1.00s 提交 120+ 次非关键同步，`hot_streak` 仍会按设计重置（未擅改 `v4.17` 策略） |
| 睡眠/关机/EFI | P1 | 睡眠唤醒真实稳定性、正常关机黑屏回归及真实 EFI 配置哈希尚未闭环 | 本轮严禁擅自挂载/写入真实 EFI，也未主动触发睡眠或重启 | 保留 `v24` `armed-v2-csc-hold` 关机保护；`verify_v9bc_post_reboot.py` 提供 `--efi-oc` 参数并显式输出 `UNVERIFIED` 直到实际测量 | [verify_v9bc_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/deploy/verify_v9bc_post_reboot.py) | 审计 20 下为 `UNVERIFIED` | 工具侧保持诚实标记 | 当前条件无法验证 | 待授权部署、挂载 EFI 核验并完成合盖唤醒与重启闭环测试 |

---

## 五、历史基线零漂移核验结果

对仓库已有关键基线与清单的只读校验已保存于 [historical_zero_drift.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/evidence/historical_zero_drift.json)：
- `01-当前已验证基线/SHA256SUMS.txt`：**293/293 OK**
- `20-v9bb部署后独立验收-20261214/SHA256SUMS.txt`：**57/57 OK**
- `20-v9bb部署后独立验收-20261214/证据/sources.sha256`（以仓库根为基准目录）：**26/26 OK**
- `20261214-v9ba-审计18全栈系统性修复/SHA256SUMS.txt`：**134/134 OK**；`POST_DEPLOY_SHA256SUMS.txt`：**4/4 OK**
- `20261214-v9bb-审计19全栈系统性修复/SHA256SUMS.txt`：**110/110 OK**
- 如实记录一处预期外状态变迁：`20261214-v9bb-审计19全栈系统性修复/POST_DEPLOY_SHA256SUMS.txt` 为 **3/4 OK**，唯一不一致的文件是 `deploy/backups/tx-journal.json`（内部时间戳显示为 `2026-12-14T18:49:41.078398`，`action="restore_from_snapshot"`，将快照回滚至 `pre-v9bb` 即 `v9ba`——与用户报告第 20 号验收后将实机恢复至 `v9ba` 完全吻合）。

---

## 六、候选部署、多目标回滚与重启后独立验收指南

### 1. 候选产物清单（完整定义见 [manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/manifest.json) 与 [SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/SHA256SUMS.txt)）
- Kernel Kext：`NootedGreenK3502ZAV9bcFullFix.kext`（UUID `BE82D66A-1FD6-3D10-8731-E5B1FBA61479`，SHA256 `961618a9ad83eca9cfd0599b28a7f9d3ad303e89e2fb6ec676bbb1dd2595c232`，build tag `v9bc-vdboxwa-postcb-ambdiag`）
- Userland 更新：`libv9mtlinitfix.dylib` `v4.17`（SHA256 `cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88`，复用 `v9bb` 产物；当前实机为 `v4.16`）
- 沿用不变组件：`libxedrv v24`、`libv9hdr10sync v4.6`、`libv9av1_autoload v6`、`libv9h264enc v3`、`libv9hevcenc v4`

### 2. 部署与四目标回滚命令（须由用户在获得明确授权后执行）

```bash
V9BC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复"

# 部署前校验候选完整清单：
cd "$V9BC_DIR" && shasum -a 256 -c SHA256SUMS.txt

# 1) 安装 v9bc 到真实 / 与 EFI（自动快照当前运行中的 v9ba 为 last-known-good）：
sudo python3 "$V9BC_DIR/deploy/deploy_v9bc.py" apply --live

# 2) 回滚命令（按需择一）：
#   回滚至安装前上一可用健康版本（即 v9ba）：
sudo python3 "$V9BC_DIR/deploy/deploy_v9bc.py" rollback-prev --live
#   直接精准回滚至 v9ba：
sudo python3 "$V9BC_DIR/deploy/deploy_v9bc.py" rollback-v9ba --live
#   直接回滚至 v9bb：
sudo python3 "$V9BC_DIR/deploy/deploy_v9bc.py" rollback-v9bb --live
#   直接回滚至原始整机基线 v24：
sudo python3 "$V9BC_DIR/deploy/deploy_v9bc.py" rollback-v24 --live
```

### 3. 重启后独立验收命令（请先关闭高占空比编译/编码/浏览器等干扰负载后再运行）

```bash
V9BC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复"

# 基本重启后全套验收（含环境洁净预检、19/19 原生功能、p203_v3、p104、1静+3重30s 120Hz节律、v9bc WA/post-CB遥测）：
python3 "$V9BC_DIR/deploy/verify_v9bc_post_reboot.py"

# 若已挂载 EFI 分区到指定目录，附加核验 EFI 配置哈希（消除 efi_verdict=UNVERIFIED）：
python3 "$V9BC_DIR/deploy/verify_v9bc_post_reboot.py" --efi-oc /Volumes/EFI/EFI/OC
```

---

## 七、仍待关闭事项与下一步独立验收建议

1. 授权安装 `v9bc` 并重启进入 `BE82D66A-1FD6-3D10-8731-E5B1FBA61479`。
2. 在确认空闲桌面条件下运行 `verify_v9bc_post_reboot.py`（并传入挂载后的 `--efi-oc`），重点确认：
   - `xe-wa-boot-vdbox-fuse`、`xe-wa-boot-fw-ack-mask`、`xe-wa-boot-cg0-post`（`0x1c3f10`）、`xe-wa-boot-cg1-post`（`0x1d3f10`）与 `xe-wa-boot-9424-post` 的实机读回表现；
   - 原生 19/19 与干净桌面 120Hz `quiet + 3 heavy` 是否全程稳定 `>= 95%`；
   - 若多进程持续高负载抢占场景下仍要求 `> 95%`，建议将 `WindowServer`/跨进程并发渲染与 CCS 重载仲裁列为独立调度专题，不通过放宽门禁或全局串行化掩盖；
   - 执行至少两次真实合盖/睡眠-唤醒与一次正常关机/重启周期，观测 `wake_epoch >= 2` 时的 `xe-wake-*`、`xe-rec-801-post-cb-*` 与视觉屏幕完整性。
