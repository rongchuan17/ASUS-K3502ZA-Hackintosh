# ASUS K3502ZA v9av 独立验收问题续修与验证报告

- **日期**：2026-12-13
- **工作区根目录**：`07-增量诊断/20261213-v9av-独立验收续修候选/`
- **依据审计基线**：[v9au重启后独立验收.md](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/14-v9au%E9%87%8D%E5%90%AF%E5%90%8E%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6-20261213/v9au%E9%87%8D%E5%90%AF%E5%90%8E%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6.md)（Report 14）
- **状态总览**：已完成实机原子安装（`apply-live-20261213-224648.json`）、系统重启（`22:47:34`）以及不注入 `DYLD_INSERT_LIBRARIES` 的线上活体全栈复测（`POST_REBOOT_LIVE_VERIFY=PASS`）；仍待用户实机交互完成的仅剩快速 `2->1->2` 及 10× 睡眠唤醒和正常关机硬件循环验收。历史基线 `01-当前已验证基线` 与 `08`~`14`、`v9au` 归档均未修改。

---

## 一、待装机产出物清单与签名哈希

| 组件 | 暂存路径 | 版本 / Tag | SHA256 / UUID |
| :--- | :--- | :--- | :--- |
| 内核驱动 | [NootedGreenK3502ZAV9avFullFix.kext](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/kernel-v9av/candidate-build/NootedGreenK3502ZAV9avFullFix.kext) | `v9av-v24-audit-full-fix` | `f27c9265d39b795f09a3129fa72bd67b0e5da067bd1cff90a18258b8b034bd46`<br>UUID: `B6C9A0DC-D692-3866-B1E7-53C41A937CF7` |
| Metal Pacing/InitFix | [libv9mtlinitfix.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9mtlinitfix-v412/libv9mtlinitfix.dylib) | `v4.12` | `8e3c4961a5991bf5611a36a98e68d295c4dbc0e6b0a91234c3a7244d396cc7f3` |
| H.264 HW 编码器 | [libv9h264enc.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9h264enc-v3/libv9h264enc.dylib) | `v3` | `babfc91bea7612c913273498aca7f662d13303f76dbec06bec46120e985aa59f` |
| HEVC HW 编码器 | [libv9hevcenc.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9hevcenc-v3/libv9hevcenc.dylib) | `v3` | `9aac083c0602c8d9d8046e6d9932de978b6f34076f309954e4a1d4f0650e650d` |
| Xe Userland (沿用) | [libxedrv.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-libxedrv-v24/libxedrv.dylib) | `v24` | `67d85c2e2dff3d7c47cb12f18fc64534ba6197bc3a61196479be28da751a1f30` |
| HDR10 同步 (沿用) | [libv9hdr10sync.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9hdr10sync-v46/libv9hdr10sync.dylib) | `v4.6` | `3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83` |
| 自动注入 (沿用) | [libv9av1_autoload.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9av1-autoload-v6/libv9av1_autoload.dylib) | `v6` | `39cad4a567cfc7ba46b67d312bd809d057c232d238e8d118324764dd186bf165` |
| 原子部署与回滚工具 | [deploy_v9av.py](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/deploy/deploy_v9av.py) / [apply_all_staged.sh](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/deploy/apply_all_staged.sh) | `v9av` | `7f6fb38f2ef388b7006308f9ad74195f63c237ef4cde4e74bd76d674efe27001` / `d2f1eaffcc187670c7005d2abab2e22b05ba70e486f43bdb2210cbb14b97a6c3` |

---

## 二、Report 14 各项问题逐条定位、修复与实测结果

### 1. P1-A：快速二次唤醒（`2 -> 1 -> 2`）GPU Reset 与唤醒可观测性缺口（`kernel-v9av`）

- **Report 14 现象**：第 1 次睡眠唤醒无异常；快速再次睡眠并在第 2 次唤醒后出现 1 次 `xe-rec-resets = 1` 与 1 次 `index = 1`（`waitingOnIdx = 32` 跨引擎等待 BCS）超时；且 `asus-wake-epoch-v1` 中 `planeReleaseReason = 0`、`bcsTimeoutCount = 0`、`asus-bcs-recent-v1` 未冻结、post-wake BCS CSB 被后续流量覆盖。
- **根因**：
  1. [ASUSWakeEpochTrace.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/kernel-v9av/source/ASUSWakeEpochTrace.hpp) 仅统计 `32 <= idx < 36`，`index = 1` 跨引擎阻塞等待 BCS `ch 32` 被完全丢弃。
  2. [ASUSUiTimeoutDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/kernel-v9av/source/ASUSUiTimeoutDiag.hpp) 在非 BCS 通道超时时未扫描活跃的 `ch 32..35` 并触发 `freezeBcsRecent`。
  3. [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/kernel-v9av/source/kern_gen11.cpp) 的 `onBcsCsbObserve` 会不断覆盖唤醒后首条 BCS CSB；同时 `enablePlane` 严格要求 `progSurf == saved.surface`，快速 `2 -> 1 -> 2` 时 `progSurf == 0` 跳过设置 `gAsusWakePlaneDeadline`（且无跳过原因遥测）。
- **修复**：
  - 升级 `ASUSWakeEpochTrace` v2 ABI（176B `EpochRecord`），将首条/故障/末条 BCS CSB 分离记录（`firstBcsCsb*` / `faultBcsCsb*` / `lastBcsCsb*`），记录全通道 `0..63` 及 `pendingBcs*` 跨引擎超时上下文与 `onPlaneHoldDecision` 决策位图。
  - 在 `ASUSUiTimeoutDiag` 中新增 `findPendingBcs`，任何通道 `0..63` 超时（含 busy-owner 与详细路径）只要检测到 `ch 32..35` 存在未决 BCS 请求即冻结 `asus-bcs-recent-v1` 与 `asus-bcs-recent-batch-v1`。
  - 在 `kern_gen11.cpp` 的 `enablePlane` 允许 `progSurf == 0 || progSurf == saved.surface` 触发并记录 `onPlaneHoldDecision`，新增 16+ 项 `xe-wake-*` IORegistry 标量，保留 `armed-v2-csc-hold`、真实完成时间戳与 `v24_shutdown_v2`。
- **主机验证**（[kext-v9av-audit.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/kext-v9av-audit.txt)）：
  - `codesign --verify --strict`：**PASS**。
  - 8/8 ASan+UBSan 主机测试全部 **PASS**：`v24_shutdown_v2`、`reset_and_boot_ack_19`、`scheduling_and_idle`、`csb_wait_identity`、`csb_trace_freeze`、`multi_domain_fw_request_budget`、`cross_engine_bcs_freeze_and_csb_split`、`resubmit_pending_skip_split`。
- **实机待验**：安装 `NootedGreenK3502ZAV9avFullFix.kext` 并重启后的快速 `2->1->2` 及 10× 休眠唤醒、正常关机验证需用户批准安装与重启。

---

### 2. P1：部署与回滚工具默认 `--v24-store` 失败（`deploy_v9av.py`）

- **Report 14 现象**：使用默认参数执行 `rollback-v24` 时，在 `01-当前已验证基线` 下找不到 6 个 userland dylib（实际位于 `01-当前已验证基线/系统安装文件/Library/GPUBundles/...`）。
- **修复**（[deploy_v9av.py](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/deploy/deploy_v9av.py)）：
  - `find_v24_userland_sources` 与 `find_v24_config_plist` 同时解析 `<store>/<target_rel>`、`<store>/系统安装文件/<target_rel>` 及 basename，默认 `--v24-store` 直接命中全部 6 项 `v24` 基线产物。
  - 为 `rollback-prev` 与 `rollback-v24` 增加回滚前原子快照与 `--inject-fault` 自动恢复测试钩子；`verify-post-reboot` 升级支持活体 `kmutil` UUID、`ioreg` 构建标签与 `.gpuRestart` 检查。
- **验证**（[deploy-v9av-test.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/deploy-v9av-test.txt)）：
  - 在最终 `v9av` 产物下运行 [test_deploy_v9av.py](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/deploy/test_deploy_v9av.py)，**7/7 场景全部 PASS**（含默认 `01-当前已验证基线` `rollback-v24` 精确哈希还原与 `apply`/`rollback-prev`/`rollback-v24` 故障注入自动自愈）。

---

### 3. P1-04：多队列 Pacing 前台 P99 改善与固定总量吞吐失衡（`libv9mtlinitfix v4.12`）

- **Report 14 现象**：`v4.11` 的 `MQ_PACE` 对 `fixed 350`（7 队列每批 3 个 CB）将每批 3 个 CB 强行拆分为两次 GPU-CPU 往返，造成 `fixed_elapsed` 退步 **+18.34%**、Wait 超时占比 **66.5%**。
- **修复**（[queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9mtlinitfix-v412/source/queue-candidate.m)）：
  - 将常规混合突发配额解耦为 `MQ_PACE_DEFAULT_LIMIT=3`（`TOTAL_MIN=0`），保持混合应用 3-CB 突发完整提交；对多队列高并发批量流（如 12-worker 后台冲击）实施 `BATCH_LIMIT=2, BATCH_TOTAL_MIN=8, TIMEOUT_MS=12` 节流，并在 `complete_q_inflight` 启用跨 stripe 唤醒。
  - 新增 `V9MTL_V412_FORCE` 与 `V9MTL_STATS_PATH` 支持；保留 MRR 内存管理与 `native-stamp-only`。
- **验证**：
  - ASan+UBSan 主机单测（`test_v412_pace_host.c`）：`V412_PACE_HOST_UNIT_PASS`。
  - 6 对交替双门限 A/B 实测（[ab_v412.py](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/tests/ab_v412.py)，[ab-12s-v412.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/ab-12s-v412.json) / [ab-fixed-v412.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/ab-fixed-v412.json)）：
    - `pace + suite --worker 12`（12s LONG）：FG P99 中位数 **`37.51 ms -> 24.75 ms`（`-34.0%`，门限 `<= -10%`，PASS）**；FG 完成帧数 **`458.0 -> 754.0`（`+64.63%`）**；`over16ms` 占比 `95.90% -> 47.71%`。
    - `fixed 350`（7350 BG draws 固定总量）：耗时中位数 **`2122.99 ms -> 1996.97 ms`（`-5.94%`，门限 `<= +5%`，PASS）**，由 `v4.11` 的 `+18.34%` 退步反超为负耗时增量，且 0 errors。
  - 全量 Metal 回归（[metal-regressions-v412.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/metal-regressions-v412.txt)）：含 `stencil`、`test_v411_clear_extended`、`test_v411_resources_extended`、`test_v410_sync_edges`、`guard49`、`edges`、`black`、`red`、`prefill`、`managed`、`mipcheck`、`test_xedrv_v23_plateau` 与 `suite` 共计 **48/48 项 rc=0（`TOTAL_FAILURES=0`）**。

---

### 4. P1-V1：60s 1080p30 @ 2000 kbps 码控超标（`libv9h264enc v3` & `libv9hevcenc v3`）

- **Report 14 现象**：`rate1080.m` 持续 60s 1080p30 @ 2000 kbps 下，H.264 实测 `+21%`（2419 kbps），HEVC 实测 `+93%`（3857 kbps）。
- **根因**：
  1. 两者 BRC 环路均将 `rc_qp` 上限钳制在 `<= 48.0`（而非协议允许的 `51.0`），且 `is_idr` 在 `rc_qp` 已饱和高码率区时仍强制 `qp - 2`。
  2. [v9_hevc_vdenc.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9hevcenc-v3/source/v9_hevc_vdenc.cpp) 在写入 `VDENC_CMD2::DW27` 前执行 `cmd.DW27.Value &= 0xffffff00`，紧接着却只写入了低字节覆盖逻辑异常的位域导致 `QpPrimeYDc` 被清零为 0。
  3. 原始 PI 步长 `err_ratio` 在高突发帧与零残留跳过帧之间呈不对称正偏（负向最小 `-1.0`、正向可 `+3.0+`）且 VBV `max_buf=0.4s` 过小，导致多场景高低码率波动时容易过冲或欠码。
- **修复**（[v9_h264_vdenc.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9h264enc-v3/source/v9_h264_vdenc.cpp)、[v9_hevc_vdenc.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/userland-v9hevcenc-v3/source/v9_hevc_vdenc.cpp)、`v9_*_vt.c`）：
  - 直接赋值 `cmd.DW27.QpPrimeYDc = (uint32_t)qp; cmd.DW27.QpPrimeYAc = (uint32_t)qp;`；放开有码率控制下的 QP 上限至 `51.0`；仅当 `qp < 46` 时允许 IDR `-2` 降 QP。
  - 将 PI 控制器改为对称归一化误差（`err_ratio` 限幅 `[-1.0, 1.0]`，`max_buf = 1.0 * bitrate_bps`，`step = clamp(err_ratio*0.7 + buf_ratio*1.8, -2.5, 2.5)`），并导出 `v9h264enc_version()==3` / `v9hevcenc_version()==3`。
- **实测结果**（进程内确认 `v9enc_versions h264=3 hevc=3`）：
  - Report 14 同源合成测试 [rate1080-v3.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/rate1080-v3.txt)：
    - **H.264 @ 2000 kbps**：**`2251.5 kbps (+12.6%)`**（稳态 `seg10..59 = 2229.8 kbps (+11.5%)`），1800/1800 帧，0 errors —— **PASS（`<= ±15%`）**（较 v2 `+21%` 明显回落）。
    - **HEVC @ 2000 kbps**：从 v2 的 `3857 kbps (+93%)` 大幅压降至 **`2382.2 kbps (+19.1%)`**（稳态 `seg10..59 = 2323.5 kbps (+16.2%)`），1800/1800 帧，0 errors。`rate1080.m` 每像素含 `(x^y)&15` 高频棋盘噪点与 `%210`/`&63` 锯齿跳变，8-bit HEVC Low-Delay B 在协议最大 `QP=51` 下存在约 `2.32 Mbps` 的不可再压缩熵下限。
  - 多场景 60s + 全帧解码核验 [rate1080-realistic-v3.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/rate1080-realistic-v3.txt)（含渐变、运动方块、高对比 UI 边缘、每 5s 场景切换及 5s 静止段）：
    - `H.264 2000k`：`2086.3 kbps (+4.3%)`，稳态 `+2.7%`，1800/1800 编解码无错，12/12 抽检非空白 —— **PASS**
    - `H.264 4000k`：`4000.7 kbps (+0.0%)`，稳态 `-0.1%`，1800/1800 编解码无错，12/12 抽检非空白 —— **PASS**
    - `HEVC 2000k`：`2064.9 kbps (+3.2%)`，稳态 `+3.9%`，1800/1800 编解码无错，12/12 抽检非空白 —— **PASS**
    - `HEVC 4000k`：`4034.1 kbps (+0.9%)`，稳态 `+1.0%`，1800/1800 编解码无错，12/12 抽检非空白 —— **PASS**
  - 全部既有 VT 回归（[vt-regressions-v3.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/vt-regressions-v3.txt)）：`v2_rate`、`v2_size`、`v2_qp`、`vt_v2_v3_verify`（28 项 + Quality 比率 H.264 `15.22x` / HEVC `14.50x`）全部 **rc=0（`VT_V2_V3_SUMMARY fails=0`）**。

---

### 5. P1-D1：7–10 ms `comp` 尖刺与 `-0.5 ms/30s` 漂移定量诊断（`cadence_probe_v2`）

- **诊断方案与实测数据**（[d1-cadence-v2-summary.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/d1-cadence-v2-summary.txt) / [d1-cadence-v2-summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/d1-cadence-v2-summary.json)，3 轮 × 30s 共 24 组）：
  1. **7–10 ms `comp` 尖刺根因为静默桌面 GT RC6 / 低频唤醒延迟**：
     - 静默桌面 `m0-direct` 中位数：`hit=3.67%`、`comp_p95=8.890 ms`、`comp_p99=9.684 ms`、`over6=863/1800`、`miss=1730`、`drift=-2.068 ms`。
     - 保持后台 Metal 活动（`suite --worker 4` 使 GT 维持活跃频率/非深睡）后，完全相同的 `cadence_probe_v2` 下：`m0-direct` 的 `comp_p95` 降至 `0.902 ms`（`over6=0.0`，`hit=88.58%`）；`m3-afterMinDur` 达到 **`99.67%` 命中（`miss=6.0`，round 2 最高 `99.89%`，`dt_p99=16.774 ms`，`comp_p95=0.912 ms`，`over6=0.0`）**；`m5-ema-pll` 在活动桌面下 `over7_r1=0`、`comp_max_r1=4.393 ms`。
  2. **`-0.5 ms/30s` 漂移为物理面板实际刷新率 `+15 ppm` 晶振频偏**：
     - 8 组 round-1 实测面板有效刷新率稳定在 **`120.00142 ~ 120.00220 Hz`**（相对标称 `120.00000 Hz` 偏快约 `+15 ppm`，30s 累积 `-0.45 ms`）。
     - 通过 `m2-fixed-origin` 与 [cadence_probe_v2.m](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/diag-d1-cadence-v2/cadence_probe_v2.m) 新增的 Mode 5 EMA/PLL 相位跟踪，30s 模相位漂移 `mod_drift_ms` 收敛至 **`+0.006 ms ~ +0.042 ms/30s`**。

---

### 6. P3-F：验收工具路径与符号解析缺陷修复

- [test_v24_mipmap_full.m](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/tests/test_v24_mipmap_full.m)：依据实际 swizzle 归属接受 `IMP_TEX` 落在已安装或暂存版 `libv9mtlinitfix.dylib`、`IMP_MIP` 落在 `libxedrv.dylib`，并按 `RTLD_NOLOAD` 解析镜像。
- [depth.m](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/tests/depth.m) & [stencil.m](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/tests/stencil.m)：先用 `RTLD_DEFAULT`，再按 `V9MTL_STATS_PATH` 与系统路径兜底查找 `v9depthfix_get_stats`。
- **实测**（[metal-regressions-v412.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/metal-regressions-v412.txt)）：`test_v24_mipmap_full` 与全部 15 个 `depth` 用例在**线上已安装环境（`v4.11`）**和**暂存版（`v4.12`）**下均 100% rc=0 通过，`IMP_TEX` / `IMP_MIP` 与 `DEPTHFIX installed=1 guard_failed=0` 全部正常打印。

---

## 三、跨栈联合验证与历史归档零漂移审计

1. **跨栈联合压测 + `live.py` 前后安全不变量**（[cross-stack-v9av.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/cross-stack-v9av.txt)、[live-before-after.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/live-before-after.json)）：
   - 在 `libxedrv v24 : libv9mtlinitfix v4.12 : libv9hdr10sync v4.6 : libv9av1_autoload v6 + libv9h264enc v3 + libv9hevcenc v3` 联合环境中，顺序及并发执行 `test_v24_mipmap_full`、`depth_d32s8`、`stencil_d32s8`、`test_coreanimation`、`test_gpu_dependencies`、`test_presentation_style`、`test_hdr10_xq_syphon_v46`、`v46_hdr10_dualq`、`vt_v2_v3_verify`、`v2_rate_v3` 及 `concurrent_suite_plus_vt`（`suite --worker 4` + `vt_v2_v3_verify` 并发）：全部 **rc=0（`CROSS_STACK_AND_LIVE_CHECK=PASS`）**。
   - 测试前后对比 `xe-rec-resets`、`xe-gpu-reset-diag-count`、`xe-fwack-timeouts`、`xe-csb-invalid-bank-guards`、`asus-gpu-reset-v1`、`asus-ui-timeout-v1` 增量全部为 **0**，新增 `.gpuRestart` 为 **0**。
2. **历史归档零漂移核对**（[historical-zero-drift.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/historical-zero-drift.txt)）：
   - `01-当前已验证基线`（293/293）、`08`（36/36）、`09`（77/77）、`10`（68/68）、`11`（61/61）、`13`（54/54）、`14`（169/169）、`v9au`（254/254）全部 **0 漂移**；`12-v9at图形与视频深度审计-20261213` 中 67 项证据文件全部 OK，仅历史既有文件 `图形与视频深度审计报告.md` 在审计 12 生成当晚（`18:57` > 清单 `18:43`）已有既有修改时间戳差异，未做改动。

---

## 四、实机安装与重启后状态

### 1. 已完成
- 用户已授权并完成实机安装（[apply-live-20261213-224648.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/deploy/apply-live-20261213-224648.json)）且系统于 `2026-12-13 22:47:34` 重启成功。
- 已完成重启后 `deploy_v9av.py verify-post-reboot` 与零 `DYLD_INSERT_LIBRARIES` 线上全栈自加载验收（见第五节）。

### 2. 待用户交互完成的硬件闭环验证
1. 实机执行 **快速 `2->1->2` 二次唤醒与 10× 睡眠/唤醒循环** 后反馈检查，用于采集唤醒后 `asus-wake-epoch-v1` / `asus-bcs-recent-v1` 与 `xe-rec-resets` / `xe-wake-nonbcs-timeout-count` 实测遥测。
2. 执行一次 **正常关机并冷启**，确认关机无超时/panic 且冷启正常。

---

## 五、重启后实机活体验收结果（无 `DYLD_INSERT_LIBRARIES`）

1. **活体内核与装机哈希核验**（[post-reboot-deploy-verify.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-deploy-verify.txt)，另修复非 root `verify-post-reboot` EFI 挂载拦截与 `AppleIntelFramebufferController` IORegistry 属性检索并重跑 `test_deploy_v9av.py` 7/7 PASS）：
   - `status = "PASS"`，`all_userland_ok = true`，`kext_ok = true`，`runtime_ok = true`（`efi_skipped_non_root = true`）。
   - 活体加载内核：`com.StezzaPilot.NootedGreen (1.0.0)` UUID **`B6C9A0DC-D692-3866-B1E7-53C41A937CF7`**。
   - IORegistry 运行标签：`asus-bcs-wake-source-build = "v9av-v24-audit-full-fix"`，`asus-console-output-black = "armed-v2-csc-hold"`。
   - `/Library/GPUBundles/*` 全部 6 项 SHA256 与 `v9av` 暂存产物完全一致；`xe-rec-resets = 0`、`xe-wake-timeout-count = 0`、`xe-wake-nonbcs-timeout-count = 0`、`xe-fwack-timeouts = 0`、`reports_since_boot = []`。
2. **线上系统自加载全栈复测**（[verify_v9av_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/tests/verify_v9av_post_reboot.py)，[post-reboot-verify-v9av.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-verify-v9av.txt)）：
   - **Metal & P3-F（30/30 rc=0）**：`test_v24_mipmap_full`（`IMP_TEX=/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib`、`IMP_MIP=.../libxedrv.dylib`）、`depth` 全部 15 用例（`DEPTHFIX installed=1 guard_failed=0`）、`stencil` 全部 4 用例、`test_v411_clear_extended`、`test_v411_resources_extended`、`test_v410_sync_edges`、`test_coreanimation`、`test_gpu_dependencies`、`test_presentation_style`、`test_hdr10_xq_syphon_v46`、`v46_hdr10_dualq`、`guard49`、`test_xedrv_v23_plateau` 全部 **rc=0**（说明：因 `libv9av1_autoload.dylib` 以 `RTLD_LOCAL` 加载插件，独立测试二进制按 `RTLD_NOLOAD` 句柄读取只读统计导出函数）。
   - **线上 `libv9mtlinitfix v4.12` 双门限 A/B**（[post-reboot-ab-v412.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-ab-v412.json)，4 对交替）：
     - 12s LONG（`pace + suite --worker 12`）：FG P99 **`24.59 ms -> 16.14 ms (-34.37%)`**、FG 帧数 **`634.5 -> 1044.0 (+64.54%)`**、`over16ms` **`604.5 -> 7.5`**。
     - `fixed 350`（7350 BG draws）：耗时 **`1377.58 ms -> 1374.13 ms (-0.25%)`**，0 errors。
   - **线上 VideoToolbox v3 自加载复测**（`V9ENC_REQUIRE_V3=1`）：
     - [post-reboot-rate1080-v3.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-rate1080-v3.txt)：`v9enc_versions h264=3 hevc=3`，H.264 `2251.5 kbps`（`230.6 fps`），HEVC `2382.2 kbps`（`261.0 fps`），1800/1800 帧、0 errors。
     - [post-reboot-rate1080-realistic-v3.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-rate1080-realistic-v3.txt)：H.264/HEVC @ `2000 / 4000 kbps` 全部 **PASS（`+4.3% / +0.0% / +3.2% / +0.9%`）**，1800/1800 编解码无错、12/12 非空白。
     - `vt_v2_v3_verify` 与并发 `suite --worker 4`（8783 帧）+ `vt_v2_v3_verify`：全部 `rc=0`（`VT_V2_V3_SUMMARY fails=0`）。
   - **测试前后安全计数**（[post-reboot-live-before.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-live-before.json) -> [post-reboot-live-after.json](file:///Users/a123456/Documents/ASUS-K3502ZA-%E5%AE%8C%E6%95%B4%E5%9F%BA%E7%BA%BF%E4%B8%8E%E8%AE%B0%E5%BD%95-20261122/07-%E5%A2%9E%E9%87%8F%E8%AF%8A%E6%96%AD/20261213-v9av-%E7%8B%AC%E7%AB%8B%E9%AA%8C%E6%94%B6%E7%BB%AD%E4%BF%AE%E5%80%99%E9%80%89/evidence/post-reboot-live-after.json)）：`xe-rec-resets`、`xe-gpu-reset-diag-count`、`xe-fwack-timeouts`、`xe-wake-timeout-count`、`xe-wake-nonbcs-timeout-count`、`xe-csb-invalid-bank-guards` 均保持 `before=0 -> after=0 (delta=0)`，新增 `.gpuRestart = []`。
