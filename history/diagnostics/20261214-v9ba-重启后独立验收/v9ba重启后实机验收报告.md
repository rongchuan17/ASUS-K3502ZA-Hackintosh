# ASUS K3502ZA — v9ba 重启后原生实机独立验收报告

**验收目录**：[20261214-v9ba-重启后独立验收](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E9%87%8D%E5%90%AF%E5%90%8E%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6)  
**被测版本**：`v9ba`（`NootedGreenK3502ZAV9baFullFix.kext` + `libv9mtlinitfix v4.16` 及全套用户态库）  
**引导会话变化**：`DF24B54E-1964-449B-A5AB-DE14E099DFB8`（`v9az`） → **`84A88A4E-644B-4C8C-A5C8-E94D11E79D29`（`v9ba`）**  
**测试环境**：零 `DYLD_INSERT_LIBRARIES`、零 `V9MTL_*_FORCE`、零 `V9MTL_INITFIX_DISABLE`，全部由 macOS 原生加载运行；严格门禁在 `python3` 与 `python3 -O` 下结果完全一致。

---

## 一、部署完整性与实机加载确认

1. **包校验与部署后校验零漂移**：
   - `v9ba` 工作目录 [SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E5%AE%A1%E8%AE%A118%E5%85%A8%E6%A0%88%E7%B3%BB%E7%BB%9F%E6%80%A7%E4%BF%AE%E5%A4%8D/SHA256SUMS.txt)（134 项）与 [POST_DEPLOY_SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E5%AE%A1%E8%AE%A118%E5%85%A8%E6%A0%88%E7%B3%BB%E7%BB%9F%E6%80%A7%E4%BF%AE%E5%A4%8D/POST_DEPLOY_SHA256SUMS.txt)（4 项：`apply-live-20261214-173703.json`、`tx-journal.json`、`last-known-good.json`、`latest-applied.json`）均校验 `OK`。
   - `sudo apply` 产生的快照 `pre-v9ba` Kext 二进制文件权限为 `-rwxr-xr-x`（非 root 可直接读取验证 SHA-256 为 `0d5fbcd8ca10e2493bea56f886512ee00a0332918651575bf7749ef35c90bf14`），实证 P3 权限修正已在实机生效。
2. **内核与用户态实际加载**：
   - `kmutil` 行：`74    0 0xffffff8006573000 0x1a1000   0x1a1000   com.StezzaPilot.NootedGreen (1.0.0) 29A36616-F37D-3A64-9E6F-4BF521E1072B`
   - `build_tag`：`v9ba-801v2-fwperdom-warep`
   - 全部 6 个用户态 dylib（含 `libv9mtlinitfix.dylib` `97e8fda772ae8cd8c5d967d5d9798d3de550f3dbb02f3c486c2dae4f137e8c61`）`MATCH`；`/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle` 为 `VERIFIED_FULL_BUNDLE`。

---

## 二、严格验收门禁裁决（[verify_v9ba_strict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E5%AE%A1%E8%AE%A118%E5%85%A8%E6%A0%88%E7%B3%BB%E7%BB%9F%E6%80%A7%E4%BF%AE%E5%A4%8D/deploy/verify_v9ba_strict.py)）

`python3`（[v9ba_strict_verdict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E9%87%8D%E5%90%AF%E5%90%8E%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6/evidence/v9ba_strict_verdict.json)）与 `python3 -O`（[v9ba_strict_verdict_opt.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E9%87%8D%E5%90%AF%E5%90%8E%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6/evidence/v9ba_strict_verdict_opt.json)）裁决字段完全一致，`exit code = 0`：

| 分项维度 | 裁决结果 | 说明 |
|---|---|---|
| `install_verdict` | **`PASS`** | 新引导会话 `84A88A4E-644B-4C8C-A5C8-E94D11E79D29`，Kext UUID/tag 及 6 个用户态库全一致 |
| `native_functional_verdict` | **`PASS`** | 19/19 原生功能大回归（多资源 105 窗口 `bad_lt16=0`、Sync、Mipmap、Depth/Stencil、HDR10 Syphon、AV1 1080p/4K10 硬件解码 SHA-256 一致） |
| `runtime_health_verdict` | **`PASS`** | 全部 6 项内核健康计数前/后均为 `0`（delta=0），当前引导会话 `dedup_current_boot=[]` |
| `cadence_hit_verdict` | **`PASS`** (`3/3`) | 重载 3/3 轮双条件命中率（valid/expected）均 `≥ 95%`，无任一轮失守 |
| `cadence_latency_verdict` | **`PASS`** | 全轮 `host_lag P50 ≤ 29.018 ms`（预算 `≤ 32.0`）、`P99 ≤ 37.347 ms`（预算 `≤ 45.0`） |
| `power_sleep_shutdown_verdict` | `UNVERIFIED` | 本次引导未执行睡眠与再次关机重启周期 |
| `efi_verdict` | `UNVERIFIED` | 运行验收时 `/Volumes/NO NAME/EFI/OC` 未挂载（`UNVERIFIED_EFI_NOT_CHECKED`） |
| **`overall_passed`** | **`true`** | `failure_reasons: []` |

---

## 三、实机测试明细（[post_reboot_v9ba.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261214-v9ba-%E9%87%8D%E5%90%AF%E5%90%8E%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6/evidence/post_reboot_v9ba.json)）

### 1. Part A 原生功能与新特性专项（零 `DYLD_INSERT_LIBRARIES`）
- **19 项继承功能回归**：**19/19 PASS**（含 `res_r15_5rounds_105w` `windows=105 bad_lt16=0 px_bad=0`、`guard49`、`test_hdr10_xq_syphon_v46`、`video:av1-1080p-8bit` `60/60`、`video:av1-4k-10bit` `15/15`）。
- **`test_p203_sync_recovery`**（原生加载 `v4.16`）：`rc=0`，`baseline_normal_ok=36`, `cooldown_noncrit_throt=200`, `cooldown_crit_bypass=40`, `recovery_normal_ok=48`, `recovery_noncrit_throt=0`, `sync_failed=0`, `avg_normal_sync_us=23`, `px_err=0`, `cb_err=0`。
- **`test_p104_gen_workload_v3`（4 队列压力 `180 bursts × 4`）**：`rc=0`，`boot_matched=1`, `counters_valid=1`, `bg_draws=2880`, `fg_frames=385`, `cb_checked=3265/3265`, `p50/p95/p99/max = 2.676/3.663/6.054/27.232 ms`，4 项健康计数 delta 均为 `0`，`kernel_clean=1`, `errors=0`。

### 2. Part B 原生 `120 Hz`（`mode 12`, `30s × 4`）实测数据
| 轮次 | `hit_valid_pct` | `hit_expected_pct` | `alt_3_1_pairs` | `host_lag P50 / P99 (ms)` | `pregpu P50 / P99 / Max (ms)` | `RCS submits` | `CCS submits` | 严格裁决 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `native-quiet-r1` | 98.72% | 98.61% | 9 | 20.115 / 28.722 | 0.241 / 1.433 / 9.372 | 6245 | 0 | PASS |
| `native-heavy-r1` | **99.72%** | **99.61%** | 1 | 20.288 / 20.840 | 3.506 / 5.921 / 8.732 | 4353 | 19697 | PASS |
| `native-heavy-r2` | **98.44%** | **98.28%** | 8 | 28.673 / 36.520 | 2.466 / 6.310 / 19.477 | 4051 | 19786 | PASS |
| `native-heavy-r3` | **98.50%** | **98.33%** | 6 | 29.018 / 37.347 | 2.328 / 7.142 / 19.812 | 4244 | 19166 | PASS |

### 3. `kernel-v9ba` 新增 IORegistry 实机遥测验证
- **ADL-P WA 启动回读真值（P1-03）**：
  - `xe-wa-boot-applicable = 7680`（`0x1e00`）
  - `xe-wa-boot-satisfied = 2048`（`0x0800`）
  - `xe-wa-boot-attempted = 5632`（`0x1600`）
  - `xe-wa-boot-verified = 4096`（`0x1000`，实机读回确认已生效）
  - `xe-wa-boot-unverifiable = 1536`（`0x0600`，因部分时钟门控 bank 离线按真值标记不可读回，不再伪报）
  - `xe-wa-boot-cg-banks = 7`
- **分域 ForceWake 策略（P2-01）变化（测试前后）**：
  - `xe-fw-hold-render-ms`: `73125 → 259954`（`+186829 ms`）
  - `xe-fw-hold-media-ms`: `144 → 1086`（`+942 ms`，Render 负载下 Media 独立按需释放，未被拖住）
  - `xe-fw-hold-blitter-ms`: `34033 → 69758`（`+35725 ms`）
  - `xe-fw-grace-hits / misses`: `37555→295673` / `1509→1814`
  - `xe-fw-stale-wake-drops = 0`，`xe-fw-inflight-before-flush = 0`
- **零故障计数（测试前 & 测试后全程）**：
  - `xe-rec-resets=0`, `xe-rec-801-seen=0`, `xe-rec-801-full-seen=0`, `xe-rec-801-blocked-only=0`, `xe-rec-wa22011802037-applied=0`, `xe-rec-wa22011802037-idle-ok=0`, `xe-rec-801-recover-ok=0`, `xe-rec-801-recover-fail=0`, `xe-wake-timeout-count=0`, `xe-fwack-timeouts=0`, `xe-csb-invalid-bank-guards=0`。

---

## 四、诚实边界说明（尚待验证项）

1. **`Wa_22011802037` 硅片硬件 801 复位恢复触发路径**：本次实机全程 `0` 次 GPU Reset，`xe-rec-801-*` 全部保持 `0`，因此故障发生时的芯片级真实恢复曲线仍未在实机复位事件中被触发；但内核加载、启动 WA 回读（`4096 verified / 1536 unverifiable`）及全套 ASan/UBSan 模拟已闭环。
2. **睡眠/唤醒与关机周期**：门禁如实输出 `power_sleep_shutdown_verdict: UNVERIFIED`（需人工合盖睡眠再唤醒一次并核查 `xe-wake-timeout-count=0` 与正常关机）。
3. **EFI 挂载静态校对**：当前会话 EFI 未自动挂载，门禁如实输出 `efi_verdict: UNVERIFIED`；如需在挂载 EFI 后复核，可运行：
   `sudo python3 .../deploy_v9ba.py --live verify-post-reboot`（挂载 `/Volumes/NO NAME` 后自动检查 `config.plist` 与 Kext SHA-256）。
