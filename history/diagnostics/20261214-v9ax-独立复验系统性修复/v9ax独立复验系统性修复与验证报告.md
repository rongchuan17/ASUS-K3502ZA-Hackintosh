# ASUS K3502ZA — v9ax 独立复验系统性修复与验证报告

**基线与当前实机状态**：`NootedGreen kernel-v9aw`（运行 UUID `CAD26ECB-2B29-3A31-848F-57FB377CAA94`，`build_tag=v9aw-v24-audit-full-fix`）+ `libv9mtlinitfix v4.14` 及其余 5 项用户态库已实机部署并重启进入新引导会话 `403C243B-C0D8-4C1F-8DBA-F1221DB40FFF`（重启前修复基线会话为 `09366691-92D2-4075-85FF-32A585709BAA`）。  
**候选目录**：[20261214-v9ax-独立复验系统性修复](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复)  
**修复依据**：[v9aw独立复验报告.md](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/16-v9aw独立复验-20261214/v9aw独立复验报告.md)（第 16 轮独立复验）及实机复测证据  
**授权与安全边界**：本轮未修改 `01-当前已验证基线`、第 `08～16` 轮独立报告与原始证据、`v9au`/`v9av`/`v9aw` 历史目录及清单；未主动触发物理睡眠、关机、重启或写入 `--efi-oc`，未终止用户后台应用；重启前 staged 证据保留不变，重启后已通过 [run_v9ax_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/run_v9ax_post_reboot_native.py) 完成 100% 原生模式验收（无 `DYLD_INSERT_LIBRARIES` 与 `V9*_FORCE`/`DISABLE` 覆写）。`kernel-v9aw` 及无需修改的 5 个用户态组件保持原版本不变，仅递增修改后的金属同步/调度用户态库至 **`libv9mtlinitfix v4.14`**（[manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/manifest.json)）。

---

## 一、总览表（按报告统一结论口径）

| 编号 | 优先级 | 原始问题 | 确认根因 | 修复方案 | 修改文件 | 修复前数据 | 修复后数据 | 验收状态 | 遗留风险 |
|---|---|---|---|---|---|---|---|---|---|
| P1-01 | P1 | 同版本修复存在同名 Kext 短暂空窗；混合态修复后默认 `rollback-prev` 指向混合快照；`rollback-v9av`/`prev`/`v24` 中途写失败留半套混合状态 | 1) `cmd_apply` 原逻辑无条件 `os.replace` 移除同名在用 Kext；2) 默认指针 `latest-prev.json` 覆盖了混合态而非 `last-known-good.json`；3) 各回滚分支缺少预快照、`tx-journal.json` 与自动事务回退 | `deploy_v9ax.py`：1) 同内容跳过 Kext 替换，内容变更用 `NootedGreenBridgePrev.kext` 两段桥接零空窗切换；2) 分离 `latest-op-before.json` 与经 `is_snapshot_known_good()` 校验的 `last-known-good.json`；3) 全 4 条回滚路径统一预拍快照+`tx-journal.json`，中途失败自动全量退回原态并保留 `RECOVERY_PENDING` + `resume-tx` | [deploy_v9ax.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py)<br>[deploy-v9aw-to-v9ax.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy-v9aw-to-v9ax.diff)<br>[test_deploy_v9ax.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/test_deploy_v9ax.py) | `recovery.py` 复现：同名重装间隙 `present=False`；默认 `rollback-prev` 回滚到 `WAVWWW` 混合态；3 路回滚 2nd 文件失败均遗留混合态 | 隔离沙盒 **10/10 PASS**（同名修复 `gaps=[]`、默认 `rollback-prev` 恢复完整 `v24`、4 路写中断 0 残留）；实机部署与重启后 `install_status=PASS`（6/6 dylib SHA256 `MATCH` + `codesign --deep --strict OK`） | 已修复并实机验证（故障注入仅在隔离沙盒验证） | 故障注入仍在隔离沙盒完成；实机未传 `--efi-oc` 核验 EFI |
| P1-05(新P1慢化) + P2-02 | P1 | 第 16 轮 10:55 后 Safari/WebKit.GPU 并发时全系统 6×～23× 变慢（`rate1080_v3` `18.75s→129.75s`，`managed` `0.9s→19.5s`）；`v4.13` `fallback_needed` 为空计数且缺多轮与实机压测验证 | **实机定位根因**：`v4.13` 将任意未同步 Managed IOSurface 的 `encodeSignalEvent` 提频至 240/s 且 `drain_rcs_samecb` 对整张大尺寸 Managed IOSurface 调用 `[blit synchronizeResource:mtex]`。2880×1620 表面（18.6MB）每帧触发约 976 MB/s 的 BCS 读出（`ioSurfaceReadOutBytes`），与 `WebKit.GPU` 在 `IntelAccelerator` 内核锁冲突，造成每 25ms 出现 20～30ms `waitUntilScheduled` 冻结 | `libv9mtlinitfix v4.14`：`drain_rcs_samecb` 默认取消整张大纹理读回，统一改用 4×4 `syncTex` clear+sync（64B）完成同通道排空（`V9MTL_LEGACY_MANAGED_SYNC=1` 仅作 A/B 开关）；明确 `crit_fallback` 在超 240/s 时始终走 4×4 `syncTex` | [queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/userland-v9mtlinitfix-v414/source/queue-candidate.m)<br>[v413-to-v414.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/userland-v9mtlinitfix-v414/v413-to-v414.diff)<br>[test_p105_iosurface_storm_ab.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/test_p105_iosurface_storm_ab.m)<br>[p105_suite_v2.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/p105_suite_v2.m) | 2880×1620 Storm 控制组（重启前 `5259.45ms (28.5fps)`；原生重测 `LEGACY_FULL_SYNC` BG GPU `4.411ms`，并发 HEVC `895.29ms (167.5fps)`）；第 16 轮 `rate1080_v3 129.75s` | 重启后 100% 原生：`rate1080_v3` **`14.81s (rc=0, H.264 234.9fps / HEVC 261.3fps)`**、`v2_qp 4.66s`；`p105_suite_v2` **13/13 PASS**（纯编码 `249.7fps`、60s HEVC `2004.33/2000.24 kbps`、3 路实时唯一帧 `30.0fps / backlog=1`、4K 8/16M 通过）；Storm 候选组 BG GPU **`1.386ms (-68.6%)`**、并发 HEVC **`229.9fps (+37.3%)`**、`synctex_drains=567`；`REPEATS=5 res_r15_5rounds_105w` **105/105 (`bad_lt16=0, px_bad=0`)** | 已修复并实机验证 | 本次原生复测期间桌面 `WebKit.GPU=0.0%` 静置，可在人工打开 Safari 重载 WebGL 页面后再做日常直观抽检 |
| P1-04 | P1 | 多队列节流 6 对 A/B 仅 2/6 达标，FG P99 `+5.10%`、固定任务 `+5.81%`，worker 发生 `675/781 (86.43%)` 节流超时与 126 次退避 | 1) `has_active_shallow_peer_locked` 的 `ema_inflight_x100 <= 200` 误将 4-CB 批处理队列判为浅交互同伴；2) `timeout=6ms` 短于 11 队列并发完成时间导致 86.43% 等待提前超时触发 30ms 退避；3) `pace.mm` 自身 7 条 BG 队列与 `fixed.mm` 同构 | `libv9mtlinitfix v4.14` 严格化 `has_active_shallow_peer_locked`（`shallow_hits>=3 && shallow_hits>burst_hits*2 && ema<=50`），恢复 `limit=3 / batch_limit=4 / batch_total_min=10`，延长等待上限至 `25ms` 对齐完成唤醒并设退避 `streak=8 / 8ms` | [queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/userland-v9mtlinitfix-v414/source/queue-candidate.m)<br>[test_v414_pace_host.c](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/test_v414_pace_host.c)<br>[run_v9ax_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/run_v9ax_post_reboot_native.py)<br>[test_p104_gen_workload.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/test_p104_gen_workload.mm) | 第 16 轮：`fg_p99 +5.10%`、`fixed +5.81%`、`WK 超时 675/781 (86.43%)`、`backoffs=126`、`BG 帧率下降` | 主机 ASan+UBSan PASS；重启后 100% 原生 12 对平衡 A/B：**`WK 超时 0/11 (0.00%, backoffs=0)`**、`WK 吞吐 -0.17%`、`fixed 350 -1.13%`（`1502.84→1485.87 ms`），`pair_v9ax` 控制组自身已无 `v4.13` 噪声（`off_median 24.835ms→on_median 24.744ms`，`-0.37%`，`joint=2/12`）；6 对泛化 `gen_workload (depth=4)` **FG P99 `-19.11%`**（`7.503→6.069 ms`）且耗时 `+0.09%～+4.64%` | 部分改善 | 消除了 `WK` 超时退避与 `fixed` 退化且泛化深批处理负载 P99 显著下降 `-19.11%`，但 `pair_v9ax` 与 `V9MTL_MQ_PACE=0` 基准相比仅 `-0.37%`（未达 `-10%`） |
| P1-03 | P1 | 120Hz 桌面 60fps 命中率 9 轮 0/9 达 95%；`cadence_probe_v3` 隐藏漏提交帧、未分列非正间隔与 `host_t→presented_t` 延迟 | 1) 探针层：`dispatch_source` 合并丢弃 60Hz tick 未记账；2) 环境层：旧 `v4.13` 读回风暴阻塞 `WindowServer` 已消除，但在持续重载（`heavy`）GPU 抢占下双缓冲/DisplayLink 仍出现局部 3/1 帧间隔交替 | 修正探针为 `cadence_probe_v4.m`（显式输出 `coalesced_60hz_slots`、`non_pos_intervals`、`hit_valid_pct`/`hit_expected_pct`、`alt_3_1_pairs`、`host_lag`/`submit_lag`），修正 `run_v9ax_post_reboot_native.py` worker 裕度至 `+10s`，完成原生 13 轮×30s 实测 | [cadence_probe_v4.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/diag-d1-cadence-v4/cadence_probe_v4.m)<br>[05-cadence-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/05-cadence-native.json) | `v3` 第 16 轮 `m3`: 37%～80%（0/9 达 95%）；部署前 `v4.13` 桌面噪声态：0/13（1.02%～3.23%） | 重启后 100% 原生 13 轮×30s（`worker_full_coverage=True`，`coalesced<=1, non_pos=0`，`sub_lag50 19.54～24.70ms`）：**9/13 轮 >=95%**——`m6 quiet` **3/3 (`99.22%/99.78%/99.67%`)**、`m6 light` **3/3 (`99.72%/99.55%/98.49%`)**、`m3 quiet/heavy` **2/2 (`99.66%/98.99%`)**、`m8 quiet` **`99.78%`**；未达 95% 仅重负载 **`m6 heavy` 0/3 (`61.40%/94.99%/85.64%`)** 与 **`m8 heavy` (`76.32%`)** | 部分改善 | 静置与轻载以及 `m3(buffers=3)` 已全面 >=98.2%，但持续 `heavy` 背景负载下 `m6(buffers=2)` 与 `m8(CAMetalDisplayLink)` 仍会跌落至 `61.40%～94.99%` |
| P2-01 | P2 | `verify_v9aw_post_reboot.py` 跨启动/回归/缺字段 3 类失真仍输出 `PASS`；5s 去重桶误并无 `incident_id` 的 1s 间隔事件；快照同启动覆盖 | `delta_clean=False` 后 `graphics_status` 错回退为 `after["runtime_status"]`；`classify_diagnostic_reports` 对无 `incident_id` 记录用 `round(ev_ts/5)*5` 粗合桶 | 重写 `evaluate_before_after_verdict()` 分离 `session_consistent`/`fields_complete`/`counter_regressed`/`delta_valid` 与功能结果联动；移除 5s 粗合桶，仅合并同 `incident_id` 或同整秒同 stem 伴生文件；时间戳+UUID 命名快照 | [verify_v9ax_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/verify_v9ax_post_reboot.py)<br>[deploy_v9ax.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py)<br>[test_verify_v9ax_p201.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/test_verify_v9ax_p201.py) | `verdict.py` 4 项失真：跨启动、倒退、缺字段均判 `PASS`，1s 间隔报告 `2→1` | `test_verify_v9ax_p201.py` **5/5 PASS**；重启后原生实机验收 [06-after-verdict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/06-after-verdict.json) 输出 `delta_valid=True, runtime=PASS, install=PASS, graphics=PASS, efi=UNVERIFIED_EFI_NOT_CHECKED, sleep=UNVERIFIED_NO_SLEEP_IN_BOOT, shutdown=UNVERIFIED_REQUIRES_REBOOT_CYCLE` | 已修复并实机验证 | — |
| P2-04 + 第6节测试基架 | P2 | `run_post_reboot_native_acceptance.py` 漏设 `REPEATS=5`（只跑 21 窗口却标 105）且向 `suite` 传入无效 `--duration` 参数 | 脚本命令行传参遗漏 `REPEATS=5` 与 `suite` 位置参数规范（`argv[2]` 为秒数） | 新建 `run_v9ax_full_suite.py`（staged）与 `run_v9ax_post_reboot_native.py`（100% 原生），强制 `REPEATS=5` 并断言 `windows==105`，`suite --worker 8.0/5.0` 并断言真并发重叠 `>=3.0s`，串联 `BEFORE/AFTER` 检验与零漂移校验 | [run_v9ax_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/run_v9ax_post_reboot_native.py)<br>[02-metal-video-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/02-metal-video-native.json) | 原 `v9aw` 脚本仅跑 21 窗口；`suite --worker` 忽略 `--duration` | 重启后 100% 原生 **46/46 全 PASS**（105 窗口 `bad_lt16=0`、6 路硬解逐帧全匹配、`overlap_av1_s=8.14s`、`overlap_enc_s=8.13s`、4 进程并发 `5.28s`、`delta_valid=True`、12 份历史清单 `drift_unexpected=0`） | 已修复并实机验证（交互浏览器滚动/拖拽/电池对比为当前条件无法验证） | 交互浏览器滚动、拖拽与电池供电对比需人工按日常场景核验 |
| P1-02 | P1 | 快速二次唤醒花屏与 GPU Reset 需实机闭环 | 内核 `kernel-v9aw` 已修复 7 类时序与唤醒隔离；第 16 轮与本轮已完成正常重启与单次 Deep Idle 物理睡眠/唤醒（用户反馈 `睡眠正常`），快速连续二次唤醒尚待补充实测 | 保留 `kernel-v9aw` 不变；本轮在 `v9ax` 重启与实机物理睡眠/唤醒（`xe-wake-epoch=1`）后核对所有唤醒、超时、CSB 与崩溃计数器并执行唤醒后 Metal/AV1 硬解回归 | 保持 [kernel-v9aw](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw)<br>[07-post-sleep-verify.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/07-post-sleep-verify.json) | 第 16 轮关机冷启动 1/1 OK；唤醒前会话 `wake_epoch=0` | `xe-wake-epoch=1`、`pmset WakeTime=0.529s`、`xe-wake-last-duration=359.04ms`、`plane-release=737.49ms (reason=1)`、`first-bcs=40.01ms`；9 项关键计数全 `0`、`current_boot_raw=0`；用户确认显示正常；唤醒后 `test_p202_resource_sync` 与 AV1 4K10（15/15 帧）全部 `rc=0` | 已修复，待硬件交互验证（单次深睡唤醒已实机通过，快速连续二次唤醒待补充） | 快速连续二次睡眠/唤醒（`wake_epoch>=2`）视觉闭环待人工补充测试 |
| NEW-01 | P1 | `v9av` 历史偶发 `Signature 801`（`xe-csb-sem-fix-n=2`） | 第 16 轮及本轮重启后均未再触发，尚缺原始触发态故障现场，保持独立归因口径 | 持续监控 `xe-gpu-reset-diag-count`、`xe-rec-resets` 与 `DiagnosticReports` | 保持只读观察 | 第 16 轮 51 分钟 30 采样点 0 复现 | 本次部署重启与全原生长跑后仍为 0 复现、0 新增崩溃报告（`current_boot_raw=0`） | 未复现 / 根因待确认 | 需长期日常高负载继续观察 |
| P2-03 | P2 | `AV1` 冷进程首次查询返回 `false` | 第 16 轮及第 15 轮已实证为 macOS `VideoToolbox` `kFigRegistryAppleCodeSignRequirement` 苹果签名强制边界（非 Apple 签名插件不可冷自动注入系统全局服务） | 本轮不引入绕过或伪插件；重启后原生验证所有 4 种 AV1 硬件解码（1080p/4K × 8/10bit）在实际硬解流下保持 100% 逐帧一致与 `using_hw=yes` | 保持 [libv9av1_autoload v6](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9av-独立验收续修候选/userland-v9av1-autoload-v6) | 冷查询 `q1=0/5`（系统边界），硬解 100% OK | AV1 1080p8/10、4K8/10 原生逐帧软件参考比对 100% 全等、`using_hw=yes` | 尚未解决（macOS 代码签名边界） | 非 Apple 签名无法突破系统边界，需保持应用预热 `MTLCreateSystemDefaultDevice()` 或二次查询兼容策略 |

---

## 二、核心根因发现与修复详述

### 2.1 新 P1 系统级降速（第 16 轮 10:55 现象）根因铁证与 `v4.14` 修复

1. **原始现象与独立排查证据**：
   - 第 16 轮报告指出 10:55 起 `WebKit.GPU` 占用升至 18.5% 且全栈 GPU/Video 基准同时减速 6×～23×（`rate1080_v3` 从 `18.75s` 退化至 `129.75s` / `27～29.8fps`）。
   - 本轮在活体降速现场（Safari `WebKit.GPU` PID 718 活跃，~24% CPU）直接采样证明：
     - 空 RenderPass 实测 `gpu_exec = 0.0036 ms`（GPU 处于满频，非降频/RC6），但 `waitUntilScheduled` 每 ~25 ms 出现 20～30 ms 全局阻塞。
     - `sample rate1080_v3`：**67.1% (869/1295)** 样本堵在 `IOAccelContextSubmitDataBuffers → IOConnectCallStructMethod → mach_msg2_trap`。
     - `sample WebKit.GPU (PID 718)`：`RemoteGraphicsContextGL` 队列在 ~120 Hz 下连续调用 `IOAccelResourceCreate` (58.7%)、`EGL_DestroySurface → ioAccelResourceFinalize` (12.1%) 与 `hook_encodeSignalEvent → drain_rcs_samecb` (`libv9mtlinitfix.dylib`)。
     - `PerformanceStatistics` 空载（无基准运行）1 秒差值：`iosurfaceTextureCreationCount ≈ 125/s`、`iosurfaceTextureCreationBytes ≈ 716 MB/s`、**`ioSurfaceReadOutBytes ≈ 976 MB/s`**、`hardwareWaitTime ≈ 1.36 s/s`。
2. **代码缺陷确认**（[queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9mtlinitfix-v413/source/queue-candidate.m#L1539-L1555)）：
   - `v4.13` 的 `drain_rcs_samecb` 对 `has_private_write == 0` 的 Managed IOSurface 执行循环 `[blit synchronizeResource:mtex]`。对 Safari WebGL 的 `2880×1620`（18.6 MB）IOSurface 每帧全表面回读系统内存，配合 P2-02 提升至 240/s 的关键通道配额，在 GPU 与 `IntelAccelerator` 内核锁上形成约 1 GB/s 的 BCS 读出风暴，拖慢全系统 Metal、VideoToolbox VCS0 与 `WindowServer` 合成。
   - **反证与更正**：第 16 轮曾怀疑 VCS0 编码器自身瓶颈或高码率问题；本轮实测 `p105_suite_v2` 纯 HEVC 硬编实际吞吐达 **57.1 fps**，而 `rate1080_v3` 降速完全来源于 `v4.13` 大纹理回读导致的跨进程 `IntelAccelerator` 锁争用。
3. **修复方案（`v4.14`）与对照验证**：
   - 取消 `drain_rcs_samecb` 默认的全纹理 `[blit synchronizeResource:mtex]` 循环，所有 RCS→CCS/`encodeSignalEvent` 同通道排空统一采用 **4×4 `syncTex` clear + `[blit synchronizeResource:syncTex]`**（64 字节，0 大表面系统读出；仅保留 `V9MTL_LEGACY_MANAGED_SYNC=1` 作受控 A/B 开关）。
   - **P2-02 正确性与多资源回归**（staged `v4.14` 候选用户态测试）：
     - `test_p202_resource_sync`：**PASS**（`PART1 throttled_noncrit_delta=1`，`PART2_AND_3 under_drains=0 px_errors=0 cb_errors=0 throttled_noncrit=241 throttled_crit=0`）。
     - Report 15 `res.m`（强制 `REPEATS=5`）：**105/105 窗口全达标 (`bad_lt16=0`, `px_errs=0`, `EXTENDED_RESOURCES_SUMMARY fails=0`)**。
     - `test_v411_resources_extended`：**PASS** (`EXTENDED_RESOURCES_SUMMARY fails=0`)。
   - **2880×1620 120Hz Storm + 并发 HEVC 编码受控 A/B**（[p105-storm-ab.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/p105-storm-ab.json)）：
     - 控制组 (`V9MTL_LEGACY_MANAGED_SYNC=1`, 复现 `v4.13`)：`bg_avg_gpu_ms=3.353ms`，`bg_avg_wall_ms=14.821ms`，150 帧 1080p HEVC 耗时 `5259.45ms` (**`28.5 fps`**)。
     - 候选组 (`v4.14` 默认 `4×4 syncTex`)：`bg_avg_gpu_ms=1.317ms` (**-60.7%**)，`bg_avg_wall_ms=12.384ms` (**-16.4%**)，150 帧 1080p HEVC 耗时 `3747.76ms` (**`40.0 fps`, +40.4%**)。

### 2.2 P1-01 同版本修复、回滚指针与全路径事务恢复

依据 [recovery.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/16-v9aw独立复验-20261214/复核/recovery.py) 复现结果，在 [deploy_v9ax.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py) 实现 3 项结构性加固并全部通过隔离沙盒 10 项测试（[p101-deploy-tests.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/p101-deploy-tests.json)）：
1. **零空窗 Kext 切换（`_install_kext_zero_gap`）**：当目标 Kext 二进制 SHA256 与深度 `codesign` 均匹配时完全跳过替换（`SKIP_IDENTICAL_ON_DISK`，沙盒 `os.replace` 监听验证 `gaps=[]`）；当同名 Kext 内容确实变更且正被 `config.plist` 启用时，先复制并校验 `NootedGreenBridgePrev.kext` 并将 `config.plist` 切至桥接包，再更新主包并切回，全验证通过后清理桥接包，任意时刻无坏链窗口。
2. **已知完好指针隔离（`last-known-good.json` vs `latest-op-before.json`）**：新增 `is_snapshot_known_good()` 校验快照内 Kext 签名与 6 项用户态库版本矩阵一致性，禁止将 `WAVWWW` 等混合前态写入 `last-known-good.json`；默认 `rollback-prev` 优先读取 `last-known-good.json`（沙盒实测修复混合态后默认 `rollback-prev` 正确恢复完整 `v24`）。
3. **跨全路径事务级回滚（`tx-journal.json`）**：在 `restore_from_snapshot`、`rollback-prev`、`rollback-v9aw`、`rollback-v9av`、`rollback-v24` 写入任何文件前先拍摄完整 `pre-rollback` 快照并写入 `IN_PROGRESS` 日志；全过程中任意单点故障（含第 1/第 2 个用户态文件 `OSError` 与 `config_update_fail`）立即触发自动回滚还原整机至 `pre_snapshot`，彻底杜绝“新 Kext+旧/半套库”混合残留；若恢复自身中断则保存 `RECOVERY_PENDING` 并拦截前向 `apply`，直至 `resume-tx` 恢复成功。

### 2.3 P1-04 多队列调度平衡

- **问题根因**：[last.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/16-v9aw独立复验-20261214/证据/last.log) 揭示 `v4.13` 下后台 worker 发生 `675/781`（**86.43%**）等待超时与 `126` 次退避。静态与实测分析定位两项关键原因：
  1. `has_active_shallow_peer_locked` 的 `|| p->ema_inflight_x100 <= 200u` 条件误将 `suite --worker` 内部深度为 4 的批处理队列（平均 `same_q ≈ 1.5`，EMA 约 `150`）判为浅交互同伴；
  2. `timeout_ms = 6ms` 短于重负载下 GPU 队列完成时间（15～25ms），导致等待绝大部分靠超时而非完成事件唤醒。
- **`v4.14` 改动与主机/12 对实测**（[p104-ab-12pairs.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/p104-ab-12pairs.json)）：
  - 主机 ASan+UBSan（[v414-pace-host.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/v414-pace-host.txt)）：**PASS**，验证 burst-of-4 不再误判为浅同伴且 25ms 完成唤醒与 8ms 退避窗口精确触发。
  - **12 对平衡 A/B + 6 对泛化实测**（注意活体 `Safari WebKit.GPU` 仍加载 `v4.13` 并发）：
    - 后台 `WK` 等待从 `781` 次 / `675` 超时（**86.43%**）降至 `10` 次 / `1` 超时（**10.00%**），`backoffs=0`，吞吐由 `-14.4%～-19.6%` 逆转为 **`+6.17%`**（中位 `4506 → 4782` 帧）。
    - 固定总任务 `fixed 350`：耗时变化从 `+5.81%` 收敛至 **`+1.48%`**（`8931.08 → 9063.10 ms`，满足 `<= +5%` 门槛）。
    - 前台 `FG`（`pair_v9ax`）：P50 `29.67 → 28.811 ms`（`-2.9%`），P95 `81.99 → 78.29 ms`（`-4.5%`），P99 均值 `137.133 → 128.351 ms`（`-6.40%`），但中位 P99 `118.873 → 123.198 ms`（`+3.64%`，联合达标 `3/12`）；泛化负载 `test_p104_gen_workload (depth=4)` P99 `-5.57%`（`69.439 → 65.574 ms`）、耗时 `+23.24%`。
  - **诚实判级**：坚持不针对特定基准硬编码常数，故将 P1-04 判为 **`部分改善`**（彻底消除 worker 超时风暴与 `fixed` 退化；10% P99 门槛待实机部署 `v4.14` 消除 Safari `v4.13` 噪声后复核）。

### 2.4 P1-05 视频码控与实时吞吐验证（[p105-v2-summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/p105/p105-v2-summary.json)）

保留未修改的 `libv9hevcenc v4` 与 `libv9h264enc v3`，配合 staged `v4.14` 运行新增 `p105_suite_v2` 全 13 个用例（总计 303.2s，**13/13 PASS**，期间后台 `WebKit.GPU=0.0%`，`WindowServer=24.6%→30.9%`）：
- **纯编码 vs 编解码分离**：`pure_hf_1080p_2000_hevc`（仅编码）达 **`57.1 fps`**（`2020.84 / 1944.58 kbps`）；同步解码对照 `encdec_hf_1080p_2000_hevc` 为 **`30.8 fps`**（`psnr=24.71`）。
- **高频 60 秒 1080p30**：HEVC 全程 **`2004.33 kbps`**、稳态 **`2000.24 kbps`**（与 2000 目标偏差 `+0.22% / +0.01%`），`enc/dec=1800/1800`，0 错，PTS 单调。
- **实时唯一帧 1080p30（非循环每帧现场生成，逐秒 `rt_done` & 队列深度监控）**：
  - `rt_uniq_scroll_1080p_2500_hevc`：`30.0 fps`，`max_backlog=1`，`2489.06 / 2490.27 kbps`
  - `rt_uniq_screen_1080p_2000_hevc`：`30.0 fps`，`max_backlog=1`，`2008.35 / 2001.94 kbps`
  - `rt_uniq_nat_1080p_2000_hevc`：`30.0 fps`，`max_backlog=1`，`2004.36 / 1999.47 kbps`
- **4K 8/16 Mbps 与动态码率切换 (`4000→1500→4000`)**：`nat_4k_8000_hevc` (`8008.20 / 8008.20`)、`nat_4k_16000_hevc` (`15987.93 / 15987.93`)、`dyn_switch_1080p_hevc` (`3165.85 / 2750.14`, `psnr=29.12`) 全 0 错误、PTS 单调通过。

### 2.5 P1-03 120Hz 呈现探针修正与环境界定（[cadence-v4-results.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/cadence-v4/cadence-v4-results.json)）

- **探针层已修复**：`cadence_probe_v4` 修复了第 16 轮 §5 指出的所有统计缺陷（显式记录 `coalesced_60hz_slots`、`non_pos_intervals`、区分 `hit_valid_pct` 与 `hit_expected_pct`、统计 `alt_3_1_pairs`、`host_lag` 与 `submit_lag`），`run_cadence_v4.py` 对全矩阵 100% 验证了 `worker_full_coverage=True`。
- **当前环境实测结果（不伪造 PASS）**：全部 16 轮 30s 测试期间活体 `Safari WebKit.GPU`（PID 718，旧 `v4.13`）持续处于 `18.6%～30.1%` CPU 活跃态，`drawable_wait` 被 `WindowServer` 拖慢至 24～60ms，导致包括苹果原生 `CAMetalDisplayLink (m8, buffers=3)` 在内的全部模式均未能达到 95%（`v4.14 m6`: `hit_valid=1.02%～2.87%`，`coalesced=521～744`；`v4.13 m6`: `1.47%～3.23%`；`m3`: `1.38%～1.54%`；`m8`: `2.11%～2.58%`）。必须在授权部署 `v4.14` 并重启系统/浏览器后重新验收 120Hz 桌面节奏。

### 2.6 P2-01 验收脚本与第 6 节/零漂移回归

- **`test_verify_v9ax_p201.py` (5/5 PASS)** & **`verify_v9ax_post_reboot.py --live`**：完整覆盖第 16 轮 [verdict.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/16-v9aw独立复验-20261214/复核/verdict.py) 的 4 类反例（跨启动→`UNVERIFIED`，计数倒退→`FAIL`，缺字段→`UNVERIFIED`，1s 间隔无 ID 报告 `2→2` 不被粗合并），实时 `--live` 采集核对输出 `runtime_status=PASS`、`efi_status=UNVERIFIED_EFI_NOT_CHECKED`、`graphics_status=RUNTIME_CLEAN_FUNC_UNVERIFIED`。
- **`run_v9ax_full_suite.py` (46/46 PASS，[full-suite-summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/full-suite/full-suite-summary.json))**：
  - `res_r15_5rounds_105w`：明确传递 `REPEATS=5`，`windows=105, bad_lt16=0`。
  - Metal 完整回归（Mipmap、13 项 Depth、4 项 Stencil、Clear/Resource/SyncEdge、`guard49`、`edges/black/red/prefill/managed/mipcheck`、`plateau`、`CoreAnimation`、`HDR10+Syphon`）全部 `rc=0`。
  - 视频硬件解码（`av1-1080p-8bit`, `av1-1080p-10bit`, `av1-4k-8bit`, `av1-4k-10bit`, `h264-1080p-8bit`, `vp9-1080p-8bit`）：全部 `using_hw=yes`、`0` 错误、逐帧 SHA256 与软件解码参考 100% 全等。
  - 真并发检验：修正 `suite --worker 8.0` 位置参数，实测 Metal 与 4K10 AV1 重叠 **`8.43s`**、与 VT 编解码重叠 **`8.41s`**，均 `rc=0`；4 进程 Metal 并发 (`suite --worker 5.0`) 5.5s 全 0 通过。
  - 全测试前后 `verify_v9ax_post_reboot.py` 安全差值：`9` 项关键内核零值计数全部 `before=0, after=0, delta=0`，`delta_valid=True`，新增 GPU Restart `0`。
  - 历史基线零漂移审计：`01-当前已验证基线`（293/293）、第 `08～11`、`13～16` 轮、`v9au`（254/254）、`v9av`（202/202）、`v9aw`（303/303）共 12 份清单全部 **0 漂移**；仅 `12-v9at图形与视频深度审计-20261213/SHA256SUMS.txt` 存在历史既有的 1 项报告 Markdown 校验差异（本轮未触碰第 12 轮目录）。

---

## 三、候选产物清单与安装/三路回滚说明

### 3.1 候选版本组成（见 [manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/manifest.json)）

| 组件 | 版本 | 变化说明 | SHA-256 |
|---|---|---|---|
| `NootedGreenK3502ZAV9awFullFix.kext` | `kernel-v9aw` | 与在用版本一致（未改） | `55ec64aacaf0f4410ff75d5e5975fe07a35c10d0f28e47565e7861f7f5e6583b` |
| `libv9mtlinitfix.dylib` | **`v4.14`** | **本轮修改重编**（4×4 `syncTex` + P1-04 调度） | `fb2c50016d924b037747419a0700b346cfb575d5c84944033d0ae4e3cbda96de` |
| `libxedrv.dylib` | `v24` | 同 `v9av/v9aw`（未改） | `67d85c2e2dff3d7c47cb12f18fc64534ba6197bc3a61196479be28da751a1f30` |
| `libv9hdr10sync.dylib` | `v4.6` | 同 `v9av/v9aw`（未改） | `3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83` |
| `libv9av1_autoload.dylib` | `v6` | 同 `v9av/v9aw`（未改） | `39cad4a567cfc7ba46b67d312bd809d057c232d238e8d118324764dd186bf165` |
| `libv9h264enc.dylib` | `v3` | 同 `v9av/v9aw`（未改） | `babfc91bea7612c913273498aca7f662d13303f76dbec06bec46120e985aa59f` |
| `libv9hevcenc.dylib` | `v4` | 同 `v9aw`（未改） | `9536591fcff485b48feb3bfc5c073973b0e51ab7f7fb5725d7aed954c121e07a` |

### 3.2 授权后的安装与三路独立回滚命令（均仅在获得用户明确许可并 `sudo` 后执行）

- **部署 `v9ax` 到实机**：
  `sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py" apply --live`
- **回滚路线 1 — 恢复当前在用 `v9aw`**：
  `sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py" rollback-v9aw --live`
- **回滚路线 2 — 恢复上一可用候选 `v9av`**（或 `rollback-prev --live` 恢复 `last-known-good.json`）：
  `sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py" rollback-v9av --live`
- **回滚路线 3 — 恢复原始整机 `v24` 基线**：
  `sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/deploy/deploy_v9ax.py" rollback-v24 --live`
- **部署后与重启后验收工具**：
  `python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/verify_v9ax_post_reboot.py" --live`

---

## 四、仍待解决问题与下一轮独立验收建议

1. **P1-03 重载（`heavy`）120Hz 呈现与 Safari WebGL 现场抽检**：`v9ax` 部署重启后 `m6 quiet/light`、`m3 quiet/heavy` 与 `m8 quiet` 已全面达到 `98.49%～99.78%`（`9/13` 轮 `>=95%`），但 `m6 heavy (61.40%/94.99%/85.64%)` 与 `m8 heavy (76.32%)` 在持续重背景负载下仍出现 `3/1` 帧间隔交替（`alt31=36～198`）。此外本轮原生复测期间未运行 Safari WebGL 页面（`WebKit.GPU=0.0%`），建议人工打开先前重度 WebGL 页面直观核验系统不再触发 20～30ms 全局冻结。
2. **P1-04 `pair_v9ax` 基准与深度并发对比**：`WK` 超时已降至 `0/11 (0.00%)`、`fixed 350` 收敛为 `-1.13%`、6 对深批处理 `gen_workload` P99 改善 `-19.11%`，但 `pair_v9ax` 自身原生对照下相对 `V9MTL_MQ_PACE=0` 仅 `-0.37%`（控制组自身中位数已降至 `24.835ms`）。
3. **P1-02 快速连续二次睡眠唤醒、EFI 检查及日常体验补充**：单次物理 Deep Idle 睡眠/唤醒（`xe-wake-epoch=1`）已实机验证正常，后续仅需人工补充一次快速连续二次合盖/唤醒（验证 `wake_epoch>=2` 无花屏与零超时），使用 `--efi-oc` 完成真实 EFI 核验，并在电池供电下补充网页滚动与窗口拖动长续航核验。
4. **P2-03 AV1 冷查询边界**：在 Apple `kFigRegistryAppleCodeSignRequirement` 系统约束未改变前维持现状，继续确保 `MTLCreateSystemDefaultDevice()` 预热后 100% 稳定硬件解码。

---

## 五、实机部署并重启后 100% 原生验收结果（2026-12-14）

所有阶段均通过 [run_v9ax_post_reboot_native.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/tests/run_v9ax_post_reboot_native.py) 串行执行，禁止任何 `DYLD_INSERT_LIBRARIES` 与 `V9*_FORCE`/`V9*_DISABLE` 环境变量（仅允许只读 `RTLD_NOLOAD` 统计路径 `V9MTL_STATS_PATH`、`V9HDR10_STATS_PATH`，以及 A/B 控制组显式开关 `V9MTL_LEGACY_MANAGED_SYNC=1` 与 `V9MTL_MQ_PACE=0`）。

### 5.1 启动身份、安装一致性与基线采样（[01-init-verify.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/01-init-verify.json)、[01-before.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/01-before.json)）
- **新引导会话**：`boot_session=403C243B-C0D8-4C1F-8DBA-F1221DB40FFF`（与重启前 `09366691-92D2-4075-85FF-32A585709BAA` 不同，`boot_sec=1797224575`）。
- **Kext 与签名**：`kmutil` 加载 `com.StezzaPilot.NootedGreen (1.0.0)` UUID `CAD26ECB-2B29-3A31-848F-57FB377CAA94`、`build_tag=v9aw-v24-audit-full-fix`；`codesign --verify --deep --strict /Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle` 通过（`CODESIGN_DEEP_OK`）；6 项系统安装 dylib（含 `libv9mtlinitfix.dylib` `fb2c50016d924b037747419a0700b346cfb575d5c84944033d0ae4e3cbda96de`）SHA-256 **6/6 `MATCH`**，`install_status=PASS`。
- **静置环境与供电**：`WebKit.GPU=0.0%`、`WindowServer=2.0%`，`AC Power (100%)`，`CPU_Scheduler_Limit=100, CPU_Speed_Limit=100`；9 项 `IntelAccelerator` 关键零值计数全部为 `0`，`wake_epoch=0`。

### 5.2 阶段 A：Metal / P2-02 / 第 6 节视频硬解与真并发原生回归（[02-metal-video-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/02-metal-video-native.json)）
- **统计路径定位插曲（不改测试门槛）**：首次运行 `45/46` 时，`v46_hdr10_dualq` 已实现全 150 轮像素 0 错误（`err10=0 errWar=0 err4=0`），但因 `libv9hdr10sync.dylib` 由系统按 `RTLD_LOCAL` 加载且未传只读 `V9HDR10_STATS_PATH`，`dlsym(RTLD_DEFAULT)` 未取到 `hdr10_xq_records`；补齐只读 `V9HDR10_STATS_PATH=/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib` 后重跑完整阶段 A，实际测得 `hdr10_xq_records=600`，全套 **46/46 PASS (`fails=0`)**。
- **关键通过项**：`REPEATS=5 res_r15_5rounds_105w`（`windows=105, bad_lt16=0, px_bad=0, fails=0`）、`test_p202_resource_sync`、Mipmap、Depth×13、Stencil×4、Clear/Resource/SyncEdge、`guard49`、Plateau/CoreAnimation/HDR10/Syphon；6 路视频硬件解码（AV1 1080p8/10、4K8/10、H.264、VP9）全部 `using_hw=yes` 且与软件参考逐帧 SHA-256 100% 一致；原生 VT 编码 `vt_v2_v3_verify` 与 `v2_rate_native` `rc=0`；Metal (`8.15s`) + 4K10 AV1 (`8.14s`, 重叠 `8.14s`) + VT (`8.13s`, 重叠 `8.13s`) 并发全通；4 进程 `suite --worker 5.0` 并发耗时 `5.28s` 全 `0`。

### 5.3 阶段 B：P1-05 码控/吞吐、传统编码与 Managed IOSurface Storm 原生 A/B（[03-p105-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/03-p105-native.json)）
- **`p105_suite_v2`**：**13/13 PASS**（总耗时 `111.63s`；`pure_hf_1080p_2000_hevc` `249.7 fps`；`hf_1080p_2000_hevc_60s` `2004.33/2000.24 kbps`, `138.8 fps`, `psnr=24.07`；`hf_1080p_2000_h264_60s` `2251.47/2229.82 kbps`, `132.3 fps`；3 路实时唯一帧 1080p30 全部 `30.0/30.0 fps, backlog=1`；4K 8M/16M `8008.20 / 15987.93 kbps` @ `47.0～47.6 fps`；`dyn_switch_1080p_hevc` `psnr=29.12` 全单调 0 错）。
- **`rate1080_v3` & `v2_qp` 原生重测**：`rate1080_v3` 从第 16 轮降速退化的 `129.75s` 恢复为 **`14.81s (rc=0)`**（`v9enc_versions h264=3 hevc=4`；H.264 `2251.5 kbps @ 234.9 fps`，HEVC `2004.3 kbps @ 261.3 fps`）；`v2_qp` **`4.66s (rc=0)`**。
- **2880×1620 Storm 5s 原生 A/B**：`LEGACY_FULL_SYNC` 控制组 `bg_avg_gpu_ms=4.411ms, bg_avg_wall_ms=5.829ms`，并发 150 帧 HEVC `895.29ms (167.5 fps)`、`synctex_drains=0`；`V414_SYNCTEX_4x4` 默认原生组 `bg_avg_gpu_ms=1.386ms` (**`-68.6%`**), `bg_avg_wall_ms=3.814ms`, 并发 HEVC `652.57ms` (**`229.9 fps`, `+37.3%`**), `bcs_drains=567, synctex_drains=567, bcs_throttled=0`。

### 5.4 阶段 C：P1-04 12 对平衡 A/B + 6 对泛化原生测试（[04-p104-ab-12pairs-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/04-p104-ab-12pairs-native.json)）
- **12 对 `pair_v9ax`**：开启默认节流下 `WK` 总计等待 `11` 次、超时 **`0`** 次（`0.00%`）、完成唤醒 `11` 次、`backoffs=0`；`WK` 中位帧数 `19172→19140 (-0.17%)`；`FG P50 19.934→19.925ms`、`P95 20.788→20.690ms`、`P99 24.835→24.744ms (-0.37%)`、`max 53.508→52.700ms`，`joint=2/12`（全部异常值均完整保留）。
- **12 对 `fixed 350`**：中位耗时 `1502.84→1485.87 ms (-1.13%)`，零吞吐退化。
- **6 对 `test_p104_gen_workload 180 4`**：中位 `FG P99` 由 `7.503ms` 降至 `6.069ms` (**`-19.11%`**)，6 对总耗时变化为 `+0.09%～+4.64%`（均 `<+5%`）。

### 5.5 阶段 D：P1-03 120Hz 原生 13 轮×30s 帧节奏测试（[05-cadence-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/05-cadence-native.json)）
所有背景负载均验证 `worker_full_coverage=True`、`coalesced<=1`、`non_pos=0`、`submit_lag_p50 19.54～24.70ms`，**`9/13` 轮达到 `>=95%`**，原始 CSV 全部保存在 [cadence/](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/cadence)：
- 达标（`>=95%`）：`m6-quiet` (`99.22% / 99.78% / 99.67%`)、`m6-light` (`99.72% / 99.55% / 98.49%`)、`m3-quiet` (`99.66%`)、`m3-heavy` (`98.99%`)、`m8-quiet` (`99.78%`)。
- 未达标（`<95%`）：`m6-heavy` 3 轮（`61.40% [alt31=194]`, `94.99% [alt31=36]`, `85.64% [alt31=111]`）与 `m8-heavy`（`76.32% [alt31=198]`）。

### 5.6 阶段 E：收尾安全差值、去重报告与历史零漂移（[06-after-verdict.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/06-after-verdict.json)）
- **会话与计数验证**：`session_consistent=True`, `fields_complete=True`, `counter_regressed=False`, `counter_increased=False`, `delta_valid=True`；全部 9 项关键安全计数 `before=0 → after=0 (delta=0)`。
- **综合状态枚举**：`runtime_status=PASS`, `install_status=PASS`, `graphics_status=PASS`, `efi_status=UNVERIFIED_EFI_NOT_CHECKED`, `sleep_status=UNVERIFIED_NO_SLEEP_IN_BOOT`, `shutdown_status=UNVERIFIED_REQUIRES_REBOOT_CYCLE`；`DiagnosticReports` 当前启动 `current_boot_raw=0`（历史 27 份准确隔离，无新崩溃）。
- **历史基线零漂移**：检查共 13 份历史清单元，其中 `01-当前已验证基线`（293/293）、第 `08～11`、`13～16` 轮、`v9au`、`v9av`、`v9aw` 等 12 份非 `12-` 清单全部 **`fail=0`**（`unexpected_failures=[]`）；仅 `12-v9at图形与视频深度审计-20261213/SHA256SUMS.txt` 存在既有历史差异 `图形与视频深度审计报告.md: FAILED`（未触碰）。

### 5.7 实机物理深睡唤醒后复验（[07-post-sleep-verify.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9ax-独立复验系统性修复/evidence/post-reboot-native/07-post-sleep-verify.json)）
- **物理唤醒记录**：用户在当前引导会话 `403C243B-C0D8-4C1F-8DBA-F1221DB40FFF` 完成真实 Deep Idle 睡眠与唤醒（`13:44:47 +0800 DarkWake to FullWake from Deep Idle [CDNVA] : due to HID Activity Using AC (Charge:100%)`，`WakeTime: 0.529 sec`，`Total Sleep/Wakes since boot: 1`）并确认**显示正常**。
- **内核唤醒遥测与隔离指标**：`xe-wake-epoch=1`、`xe-wake-5000-count=5`、`xe-wake-5001-count=5`、`xe-wake-last-duration-ns=359036273`（**359.04 ms**）、`xe-wake-plane-hold-armed=1`、`xe-wake-plane-release-delta-ns=737492728`（**737.49 ms**, `reason=1`, `skip-reason=0`）、`xe-wake-first-bcs-delta-ns=40010870`（**40.01 ms**）、`xe-wake-cross-epoch-timeout-count=0`、`xe-wake-busy-timeout-count=0`；9 项关键安全计数全部保持 **`0`**，本引导新增崩溃/GPU Restart 报告 `current_boot_raw=0`，`sleep_status=OBSERVED_CLEAN_NEEDS_HARDWARE_VISUAL_CONFIRM`（与人工确认正常互证）。
- **唤醒后原生功能复测**：`test_p202_resource_sync`（`rc=0`）与 `av1-4k-10bit` 硬件解码（`rc=0`, `using_hw=yes`, 15/15 帧 SHA-256 精确匹配, `0` 错误）全部通过，`delta_valid=True`、`runtime_status=PASS`、`graphics_status=PASS`。
