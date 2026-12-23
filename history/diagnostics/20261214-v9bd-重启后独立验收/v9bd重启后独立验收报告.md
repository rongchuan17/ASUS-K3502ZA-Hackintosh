# ASUS K3502ZA｜NootedGreen v9bd 重启后独立验收报告

日期：2026-12-14  
当前启动会话：`66C6AC5B-E41B-4D08-8DD4-7074001E58D0`（部署前会话 `B60C9C9B-7B60-4BC0-92D1-78B3B4BC4146`）  
实机加载模块：`com.StezzaPilot.NootedGreen (1.0.0)`，UUID `3F42A00A-14B1-3261-A523-29871E690945`，构建标记 `v9bd-wa-readback-801seq`  
原始完整回执：[post_reboot_v9bd.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-重启后独立验收/evidence/post_reboot_v9bd.json)  
严格门禁裁决（正常 / `-O` 双模式等价）：[v9bd_strict_verdict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-重启后独立验收/evidence/v9bd_strict_verdict.json) · [v9bd_strict_verdict_opt.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-重启后独立验收/evidence/v9bd_strict_verdict_opt.json)

---

## 一、总体结论（严格区分实机已测与未测边界）

`kernel-v9bd` 自动重启后独立验收 **通过全部自动化与运行健康门禁（`overall_passed = true`，`failure_reasons = []`）**：
- **安装与六库一致性**：`PASS`（六项用户态动态库与清单 SHA256 全匹配）。
- **原生功能回归 Part A**：**19/19 PASS**（含 `res_r15_5rounds_105w` 105 窗口全达标、Metal/Sync/Clear/Mipmap/Depth/Stencil/HDR10 及 AV1 1080p-8bit / 4K-10bit 逐帧 SHA256 硬解一致）。
- **专项回归 Part A-extra**：**PASS**（`p203_sync_recovery` 像素/同步/CB 全零错、`p104_gen_workload_v3` 3266/3266 缓冲全核对且 `boot_matched=1`）。
- **120 Hz 节律 Part B**：**轻载 1/1、重载 3/3 PASS**（三轮重载有效命中率 `97.38%～99.39%`、预期命中率 `97.22%～99.28%`、`host_lag P50 <= 20.352 ms` / `P99 <= 29.178 ms`）。
- **运行健康与 WA 阶段隔离**：`PASS`（十项关键故障计数器前后全为 `0`，当前启动无 `.gpuRestart` / 异常报告，`xe-wa-boot-stage = 1`、`xe-wa-rec-stage = 0`）。
- **明确未验证项（保持 `UNVERIFIED`）**：
  1. `efi_verdict = UNVERIFIED`（本次验收未挂载真实 EFI 分区执行 `--efi-oc` 直查）。
  2. `power_sleep_shutdown_verdict = UNVERIFIED`（尚未开展人工菜单正常关机冷启与短睡唤醒实测）。
  3. **自然 `Signature 801` 实机恢复闭环**：当前启动 `xe-rec-resets = 0`、`xe-rec-801-seen = 0`，未触发自然 GPU 重置，因此 `801` 状态机实机恢复闭环仍须后续真实事件观察，不得宣称已在实机自然触发验证。

---

## 二、部署、完整性与回滚快照核验

- 部署事务日志 [tx-journal.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/backups/tx-journal.json) 状态为 `COMMITTED`（事务 ID `tx-20261214-203334-8c0f52`），已生成部署回执 [apply-live-20261214-203334.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/apply-live-20261214-203334.json)。
- [last-known-good.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/deploy/backups/last-known-good.json) 完整保留直接上一可启动快照 `NootedGreenK3502ZAV9bcFullFix.kext`（SHA256 `961618a9ad83eca9cfd0599b28a7f9d3ad303e89e2fb6ec676bbb1dd2595c232`，`known_good=true`）。
- 工作包预部署 [SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/SHA256SUMS.txt) `99/99` 与部署后 [POST_DEPLOY_SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bd-WA回读与801关联修复/POST_DEPLOY_SHA256SUMS.txt) `4/4` 均在测试前及测试后复验 `OK`。

---

## 三、实机 WA 阶段隔离、B9/B12 回读与 801 遥测证据

测试前后两次采集（`ioreg_v9bd_before` 与 `ioreg_v9bd_after`）的关键 WA 与重置序列字段完全一致：

1. **启动与重置恢复阶段严格隔离**：
   - `xe-wa-boot-stage = 1`、`xe-wa-boot-count = 6`、`xe-wa-boot-cg-target-count = 2`。
   - `xe-wa-rec-stage = 0`、`xe-wa-rec-count = 0`、`xe-wa-rec-cg-target-count = 0`（无重置时不污染恢复计数）。
2. **B9（`0x9424`）实机固件锁定确认**：
   - `xe-wa-boot-fw-locked = 512 (0x200)`、`xe-wa-boot-reasons = 1134872 (0x00115118)`（对应 B9 原因码由旧版 `5` 明确转为 `8 = FirmwareLocked`）。
   - `xe-wa-boot-9424-pre = -2`、`xe-wa-boot-9424-post = -2`（`0xfffffffe`），同时 `xe-wa-boot-fw-ack-mask = 15 (0x0f)`、`xe-wa-boot-vdbox-fuse = 917754 (0x000e00fa)`、`xe-wa-boot-cg-banks = 51 (0x33)`、`xe-wa-boot-cg0/1/2-post = 4194304 / 4194304 / 0`。
3. **B12（`0x7304`）实机原始回读与 `MCR_SELECTOR` 关键硬件发现**：
   - `xe-wa-boot-7304-pre = 0`、`xe-wa-boot-7304-post = 0`、`xe-wa-boot-9550-pre = 1023 (0x3ff)`、`xe-wa-boot-9550-post = 1023 (0x3ff)`。
   - **关键新增现场**：**`xe-wa-boot-mcr-sel = -1895825408 (0x8f000000)`**。这在真实硅片上直接解释了为何拥有完整 `fw-ack-mask = 0x0f` 的前提下、未预先对 `0xFDC`（`MCR_SELECTOR`）导向有效 slice/subslice 时直接读取多播/多片寄存器 `0x7304` 会返回 `0`。`v9bd` 如实保留并公开该原始读值，未对 B12 伪造“写后已确认”。后续若需验证 B12 写入生效，可专门评估安全受控的 MCR 导向（steering）读取扩展。
4. **801 v5 序列状态机基态健康**：
   - `xe-rec-resets = 0`、`xe-rec-801-seen = 0`、`xe-rec-post-cb-reset-seq = 0`、`xe-rec-post-cb-await-state = 0`、`xe-rec-post-cb-await-kind = 0`、`xe-rec-post-cb-expected-ctx = -1`、`xe-rec-801-post-cb-ok = 0`、`xe-rec-801-orig-work-cb-ok = 0`、`xe-rec-rcs-post-cb-ok = 0`、`xe-rec-rcs-last-completed-seq = 0`、`xe-rec-801-last-completed-seq = 0`、`xe-rec-post-cb-superseded = 0`、`xe-rec-801-post-cb-superseded = 0`、`xe-rec-post-cb-late-ignored = 0`、`xe-rec-post-cb-ctx-mismatch = 0`。

---

## 四、功能、同步与 120 Hz 节律实测数据

### 1. Part A 原生回归与 Part A-extra
- **Part A（`19/19` PASS）**：
  - `res_r15_5rounds_105w`：`105/105` 窗口全通过（`bad_lt16=0`、`px_bad=0`）
  - `test_p202_resource_sync`、`test_v410_sync_edges`、`test_v411_resources_extended`、`test_v411_clear_extended`、`test_v24_mipmap_full`、`guard49`、`edges`、`managed`、`test_hdr10_xq_syphon_v46`、`depth`（4 组）、`stencil`（3 组）全部 `rc=0`
  - `video:av1-1080p-8bit`（`frames=60/60, hw=True, ref_match=True`）与 `video:av1-4k-10bit`（`frames=15/15, hw=True, ref_match=True`）全部通过。
- **Part A-extra**：
  - `p203_sync_recovery`：`baseline_normal_ok=36`、`cooldown_noncrit_throt=400`、`cooldown_crit_bypass=40`、`recovery_normal_ok=48`、`sync_failed=0`、`px_err=0`、`cb_err=0`
  - `p104_gen_workload_v3`：`bg_draws=2880`、`fg_frames=386`、`cb_checked=3266/3266`、`boot_matched=1`、`p50=2.669 ms`、`p95=4.180 ms`、`p99=5.195 ms`、`max=8.311 ms`、`errors=0`。

### 2. Part B 120 Hz 节律实测（纯净环境、AC 供电）
预检背景提示：`ambient_precheck` 中 `fseventsd` 短时占 CPU `73.3%`、`rcs_per_s = 83.0`（超过 `30` 阈值，故 `clean = false`，`TCXC = 72.0°C`、`rpm = 3197`）；即便存在重启初期后台背景提交，四轮均全面高分达标：

| 轮次 | 负载 | 有效命中率 | 预期命中率 | 命中 / 有效（展示） | host_lag P50 / P99 (ms) | pregpu P99 / max (ms) | dt P50 / max (ms) | rcs / ccs 提交 | 健康 |
|---|---|---:|---:|---|---:|---:|---:|---|---|
| `native-quiet-r1` | `quiet` | 99.50% | 99.39% | 1788 / 1797 (1798) | 19.869 / 20.868 | 0.395 / 5.915 | 16.666 / 25.040 | 4048 / 0 | PASS |
| `native-heavy-r1` | `heavy` | 99.39% | 99.28% | 1786 / 1797 (1798) | 20.253 / 20.903 | 6.616 / 9.934 | 16.666 / 41.674 | 4376 / 19152 | PASS |
| `native-heavy-r2` | `heavy` | 97.66% | 97.50% | 1754 / 1796 (1797) | 20.090 / 27.727 | 6.754 / 20.618 | 16.666 / 33.321 | 4016 / 18848 | PASS |
| `native-heavy-r3` | `heavy` | 97.38% | 97.22% | 1749 / 1796 (1797) | 20.352 / 29.178 | 8.144 / 18.309 | 16.666 / 33.322 | 4245 / 18838 | PASS |

- 三轮 `heavy` 后台 `worker_actual_sec = 40.407 s`（完整覆盖 30 s 前台窗口）、`worker_full_coverage = true`、`worker_errors = 0`。

---

## 五、后续建议

1. **人工完成独立电源闭环**：后续在日常使用中抽空单独确认一次菜单正常关机再冷启、一次短睡唤醒（记录无花屏与唤醒后状态），并观察长期使用中若出现 `Signature 801` 事件时 `xe-rec-801-*` 与 `xe-wa-rec-*` 的实机填充记录。
2. **EFI 实盘只读核对（可选）**：如需要求 `efi_verdict == PASS`，可挂载 EFI 后运行一次带 `--efi-oc /Volumes/EFI/EFI/OC` 的检查，核验后立即卸载。
3. **MCR 导向读取评估（可选下一项）**：结合本次实机捕获的 `xe-wa-boot-mcr-sel = 0x8f000000`，若需确认 B12（`0x7304`）实机写入生效，可在后续小版本单独评估 `MCR_SELECTOR (0xFDC)` 导向读回。
