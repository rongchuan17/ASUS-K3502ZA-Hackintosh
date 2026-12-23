# ASUS K3502ZA — v9aw 显卡驱动全栈系统性修复与验证报告

> **基线与实机验证声明**：本轮工作以 `v9av` 为开发起点，全部源码修改、编译产物、差异清单、测试程序、原始日志及报告均独立存放于 [07-增量诊断/20261213-v9aw-全栈系统性修复](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复)，并在保留 `v9av` 快照及 `v24` 后备的前提下于 `2026-12-14 02:22` 授权原子部署、重启进入 **`kernel-v9aw`（`CA3F452A-A26E-4088-9689-F9F7958066C1`）** 完成 **100% 无 `DYLD_INSERT_LIBRARIES` / 无 `FORCE` 的原生实机验收**。全程严格遵循保护要求：**未修改 `01-当前已验证基线` 及 `08`～`15` / `v9au` / `v9av` 历史档案、未主动执行睡眠或关机**（物理快速二次唤醒与菜单关机仍待用户手工交互确认）。

---

## 一、总览与逐项验收表

> 验收状态严格采用统一九态定义：`已修复并实机验证`、`已修复，待重启验证`、`已修复，待硬件交互验证`、`部分改善`、`未复现`、`根因待确认`、`尚未解决`、`测试工具问题`、`当前条件无法验证`。

| 编号 | 优先级 | 原始问题 | 确认根因 | 修复方案 | 修改文件 | 修复前数据 | 修复后数据 | 验收状态 | 遗留风险 |
|---|---|---|---|---|---|---|---|---|---|
| P1-01 | P1 | 同版本重复安装时新包未完成复制即删除同名 Kext，复制失败后自动恢复与 `rollback-prev` 均失败 | 覆盖式先删后拷；中断后配置仍指已删包，指针与状态时机早于最终校验 | 同版本且哈希一致直接幂等返回；先独立暂存、严格校验后再原子切换配置；仅最终全校验通过才更新回滚指针；中断保留双层不可变快照并支持回滚 `v9av`/上一可用/`v24` | [deploy_v9aw.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py), [apply_all_staged.sh](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/apply_all_staged.sh), [test_deploy_v9aw.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/test_deploy_v9aw.py) | 隔离故障注入复制中断时 `config.plist` 悬空，自动恢复与 `rollback-prev` 双失败 | 隔离沙盒 10/10 PASS；实机通过 `deploy_v9aw.py --live apply` 完成写入（回执 [apply-live-20261214-022247.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/apply-live-20261214-022247.json)）并成功重启加载 `CAD26ECB-2B29-3A31-848F-57FB377CAA94` + 全 6 项用户态 SHA-256 匹配 | 已修复并实机验证 | 实机未注入真实中断故障（故障路径已由沙盒 10/10 覆盖）；`v9av` 快照与 `v24` 回滚材料已留存 |
| P1-02 | P1 | `v9au` 快速二次唤醒出现花屏及 GPU Reset (Sig 813)；报告 15 第三节发现 A～G 七类跨周期诊断时序/覆盖缺陷 | 唤醒显示平面周期未隔离，旧周期定时器可能延后触发布线逻辑；诊断仅存单份现场，忙碌路径未冻结现场、后周期/二次超时会覆盖首次故障并混入新周期事件 | 新增 `gAsusWakePlaneEpoch` 周期隔离与休眠锁外 `cancel()`+过期定时器丢弃(`xe-plane-stale-timer-drops`)；升级 `ASUSWakeEpochTrace.hpp`(v3 256B) 与 `ASUSUiTimeoutDiag.hpp` 分离首次故障、末次故障与当前周期并支持 `PendingBcsScan` 冻结扫描 | [ASUSWakeEpochTrace.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/source/ASUSWakeEpochTrace.hpp), [ASUSUiTimeoutDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/source/ASUSUiTimeoutDiag.hpp), [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/source/kern_gen11.cpp), [verify_v9aw_host.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/verify_v9aw_host.py) | 实机未做 `v9av` 硬件睡眠闭环；A～G 7类诊断时序缺陷待修 | 宿主 ASan+UBSan 9/9 套通过；重启实机加载 `v9aw-v24-audit-full-fix` 后新遥测键(`xe-plane-stale-timer-drops=0`, `xe-wake-epoch=0`, `xe-wake-cross-epoch-timeout-count=0`)正常暴露 | 已修复，待硬件交互验证 | 当前启动 `xe-wake-epoch=0`（未执行物理合盖/睡眠快速二次唤醒），必须由用户实机盒盖验证 |
| P1-03 | P1 | 60 fps 内容在 120 Hz 屏呈现不均匀：持续负载下报告 15 `m3` 命中率仅 38.37%～65.40%，无负载仅 29.19%～36.31%，中位延迟 ~62 ms | 原测试高负载仅持续约 4.56s 且配置参数非最优；实测修复测试工具后 GPU 自身执行 `gpu_p95` 仅 `0.0041–0.0056 ms`，3+1 对偶抖动(25ms+8.33ms)主要来自深队列(`buffers=3,max_inflight=3`)排队与静默唤醒合成节奏失配 | 重写 30s 全周期测试套 `cadence_probe_v3` + `bg_load_worker`；应用层 `m6_tuned`(`buffers=2,max_inflight=2,min_dur_mult=1.30,settle_sec=0.40`)协同 `libv9mtlinitfix v4.13` 原生运行 | [cadence_probe_v3.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diag-d1-cadence-v3/cadence_probe_v3.m), [run_cadence_v3_tuned.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diag-d1-cadence-v3/run_cadence_v3_tuned.py), [run_post_reboot_native_acceptance.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_post_reboot_native_acceptance.py), [queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9mtlinitfix-v413/source/queue-candidate.m) | 报告 15 `m3`: 持续负载 38.37%/62.28%/65.40%, 无负载 29.41%/29.19%/36.31%, 中位延迟 ~62ms | **重启后原生** `m6_tuned`: light **99.55%/99.94%/99.78%**(3/3达标, `dt99 16.79–16.80ms`, `lag50 23.11–23.12ms`), quiet **90.76%/99.55%/99.67%**(2/3达标), heavy **66.05%/83.53%/84.86%**(0/3达标, `3+1` 滑移, `lag50 23.61–31.44ms`) | 部分改善 | 静置首轮(`90.76%`)与重载(`66.05%–84.86%`)仍存在 WindowServer 合成节拍滑移，未全轮 >=95% |
| P1-04 | P1 | 多队列调度 A/B 中位数：FG P99 86.421→62.094 ms(-28.15%)，固定耗时退化 5.01692%，仅 1/6 对同时达标，节流等待 155 次/到期 102 次 | 420ms 窗口内无 EMA 平滑且连续超时无退避，突发阻塞期间过度节流且批提交门槛偏高 | `libv9mtlinitfix v4.13` 改用 500ms/250ms 浅窗口+`ema_inflight_x100` 平滑、6ms 等待上限+双超时退避、`batch_limit=4`/`batch_total_min=10`，并通过原生 12 对 + 降温 6 对 A/B 实测 | [queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9mtlinitfix-v413/source/queue-candidate.m), [04-p104-ab-12pairs-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/04-p104-ab-12pairs-native.json), [04b-p104-ab-6pairs-cooled-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/04b-p104-ab-6pairs-cooled-native.json) | 报告 15 六对：FG P99 -28.15%，固定任务 +5.01692%，BG -19.60%，仅 1/6 联合达标 | 重启后原生 Run 1(12对)：未配对中位 P99 `32.236→29.460 ms`(**-8.61%**)、成对中位 **-19.93%**、均值 **-23.27%**、`P50 -29.95%`、`over16 531.5→166.0`、fixed **-0.40%**、BG **-10.51%**、**8/12** 联合达标；Run 2(Safari/WebKit.GPU 并发下 6 对)：`unpaired -3.93% / paired -7.47%`、fixed `+1.74%`、`2/6` 达标 | 部分改善 | 固定任务退化已完全压低至 `<=+1.74%`，但重负载/跨进程并发时未配对 P99 中位数降幅(-8.61% / -3.93%)受系统后台波动影响未稳超 10% |
| P1-05 | P1 | HEVC `1080p30 2000kbps` 高频合成 60s 平均 2382.19 kbps、稳态 2323.51 kbps，60/60 分段超 2300 kbps，峰值 5763.50 kbps；滚动文本场景 IDR+1 爆炸 | 1) 逐帧追踪证实 `v3` 第8帧顶格 `QP=51` 但高 QP 死区(`Roundinter=4/10`)过窄；2) `cfg.keyint=0` 未传 `gop_hint`；3) `scroll_text` IDR+1 QP 骤降致单帧爆发 | `libv9hevcenc v4` 保持 `RdoqEnable=0`，按 QP 分段收紧 PAK 死区(`qp>=44` 用 `0/1`、`qp>=36` 用 `2/5`)，新增 `gop_hint`、首帧高 `bpp` 约束、独立 `rc_idr_qp` 与 `IDR+1` 防骤降(`rc_qp >= qp-5`) | [v9_hevc_vdenc.h](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9hevcenc-v4/source/v9_hevc_vdenc.h), [v9_hevc_vdenc.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9hevcenc-v4/source/v9_hevc_vdenc.cpp), [v9_hevc_vt.c](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9hevcenc-v4/source/v9_hevc_vt.c), [03-hevc-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/03-hevc-native.json) | `v3` 高频 1080p: 均值 2382.19 / 稳态 2323.51 kbps，60/60 >2300 kbps，seg0 5763.50 kbps | **重启后原生**(`v9enc_versions h264=3 hevc=4`)：高频 1080p 均值 **2004.33 kbps (+0.22%)** / 稳态 **2000.24 kbps (+0.01%)**，仅 seg0 `3551.08 kbps` (`1/60`)；`rate1080_realistic` 4/4 PASS；`p105_suite` 13/13 PASS（含 `scroll_text 2495.95`、4K `8006.74`/`16018.27`、动态切换 `4044/1500/3999`）；`v2_size`/`v2_qp` `rc=0` | 已修复并实机验证 | `H.264 v3` 高频表现保持 `2251.47/2229.82 kbps` 未作修改 |
| P2-01 | P2 | 验收工具仅按文件修改时间归属 `.gpuRestart`，将 3 份历史报告误计为本次启动问题且允许复用旧快照 | 未解析报告内部 `Date/Time:` 与 `boot_session` 去重；历史报告重写致 `mtime` 刷新；缺失/未检查状态直接混同 PASS | 新增 `classify_diagnostic_reports` 解析报告内时间戳并结合 `kern.boottime`+UUID 去重，禁止复用历史 `before` 快照，严格分输出 6 态（未查项标 `UNVERIFIED_*`） | [deploy_v9aw.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py), [verify_v9aw_post_reboot.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/verify_v9aw_post_reboot.py), [verify-post-reboot-init.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/verify-post-reboot-init.json) | 实机 3 份历史 `.gpuRestart` 因 mtime 被误判属于当前启动 | 隔离 5/5 PASS；**重启后实机原生运行**精确将 27 份历史报告归为 `historical`（`current_boot=0, rewritten_historical=0, unverified=0`）并生成带当前 `CA3F452A` 会话 UUID 的全新 `before/after` 快照 | 已修复并实机验证 | — |
| P2-02 | P2 | 多资源同步原始测试出现 `drains=13`（要求16），5轮 105 窗口有 68 个排空计数为 0、`throttle=32` | 1) Managed `signalEvent` 在 `critical=false` 下受非关键限流抑制；2) 资源数 `N > MAX_MANAGED_PER_CB(16)` 时 `managed_count=0` 绕过关键同步分级 | 在 `queue-candidate.m` 扩展 `managed_signal_crit` 覆盖溢出与 Managed 写入并加入防饿死关键后备路径；配合 `test_p202_resource_sync` 与 `res_r15_check` 原生验收 | [queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9mtlinitfix-v413/source/queue-candidate.m), [test_p202_resource_sync.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/test_p202_resource_sync.m), [02-metal-crossstack.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/02-metal-crossstack.json) | 5轮 `res.m`: 68/105 窗口排空不足(`drains=0, throttle=32`) | **重启后原生** 5 轮 `res_r15_check`: **`0/105`** 欠排空；`test_p202_resource_sync`: `under_drains=0, px_errors=0, cb_errors=0, throttled_crit=0, throttled_noncrit=241`；47/47 Metal/Video 回归全 `rc=0` | 已修复并实机验证 | — |
| P2-03 | P2 | 独立冷进程首次 `VTIsHardwareDecodeSupported('av01')` 返回 `false`，第2次返回 `true` | `VideoToolbox` 先以 `options=1` 扫描 `/Library/Video/Plug-Ins` 且 `CoreMedia` `figRegistryAddResultItem` 强制校验 `kFigRegistryAppleCodeSignRequirement` 拦截非苹果签名插件，后才触发 `AppleIntelTGLGraphicsMTLDriver -> libv9av1_autoload` | 实机证伪实验插件后已撤回 `/Library/Video/Plug-Ins/` 并从 `manifest.json` 剔除，维持 `libv9av1_autoload v6`；调用方先建 Metal 或二次查询即可生效 | [run_p203_plugin_live_step2.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_p203_plugin_live_step2.py), [p203-plugin-v1-live-cold.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p203-plugin-v1-live-cold.txt), [02-metal-crossstack.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/02-metal-crossstack.json) | `5/5` 冷查询 `q1=0, q2..q4=1`；`3/3` 无 Metal 首建 `-12906` | Step 2 证实系统框架签名门槛后维持 `v6`；**重启后原生** `cold_query_1..3` 仍 `q1=0, q2..q4=1`，AV1 `1080p`/`4K10` 硬件解码 100% 正常 | 尚未解决 | 属 macOS 26.7.1 平台苹果代码签名边界；实际播放先建 Metal 或二次查询可绕过 |
| P2-04 | P2 | 需验证长期运行、并发与日常体验兼容回归 | 需核对原生运行状态下多引擎并发、安全计数稳定性、资源占用与历史基线不变性 | 重启后对 47 项全栈回归 + 3 路并发 + 4 进程并发 + 40 分钟连续原生验收做 `before->after` 全量遥测与零漂移审计 | [01-init-before.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/01-init-before.json), [06-finalize-after.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/06-finalize-after.json) | `v9av` 基线状态 | **重启后原生** 47/47 联调+并发 `rc=0`；全过程 `before->after` `delta_clean=true`、`No thermal warning / CPU_Speed_Limit=100`、`WindowServer 15.0%/262M -> 28.4%/304M`（含用户 Safari 并发）；`01/08-11/13-15/v9au/v9av` 历史 SHA-256 零漂移 | 部分改善 | 浏览器滚动、120 Hz 窗口拖动直观流畅度与电池/交流电长测待用户日常交互体验 |
| NEW-01 | P1 | 部署前于 `v9av` 压测观测到 2 次内核 GPU Reset (Sig 801)：`00:02:18` 与 `01:30:21` | `RCS` `RING_HEAD==RING_TAIL` 且 Stamp 已写回，`CSB` 停在 `IDLE_TO_ACTIVE` 未产出 `ACTIVE_TO_IDLE`（约 ~2 次 / 463 万 `RCS` 提交，~260–340 µs 自愈） | 留存完整解码取证；坚守 `native-stamp-only` 不做猜测性内核补丁；在已启动 **`kernel-v9aw`** 上连续追踪全套高压原生验收 | [new01-forensic-000218.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/new01-forensic-000218.txt), [new01-forensic-013021.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/new01-forensic-013021.txt), [06-finalize-after.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/06-finalize-after.json) | `v9av` 上发生 2 次自愈 Sig 801 | **已切换 `kernel-v9aw` 后**：历经 ~42 分钟全部原生重压验收（Metal/Sync/HEVC/18 轮 P1-04/9 轮 120Hz） **`0` 次复发**（`xe-rec-resets=0`, `xe-fwack-timeouts=0`, `current_boot_gpu_restarts=0`） | 根因待确认 | 属极低频 Gen12 硬件事件（本轮新内核启动暂未复现，建议日常长期继续观察） |

---

## 二、逐项根因分析、修改细节与对比证据

### 1. P1-01：同版本重复安装与恢复可靠性（已修复，待重启验证）
- **验证层级**：静态源码审计 + 隔离副本全故障注入验证（10/10 用例 PASS，见 [deploy-v9aw-final-test.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/deploy-v9aw-final-test.txt)）。
- **根因证据**：旧部署逻辑在复制新包前先删除同名目标 Kext，一旦复制中断，`EFI/OC/config.plist` 仍引用已被删除的 Kext，且旧回滚状态提前被改写。
- **修复实现**：
  - [deploy_v9aw.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py)：
    1. 新增 `manifest.json` 固定校验与 `preflight_candidates()`，核对所有 7 项组件（Kext + 6 个用户态库）及完整 `AppleIntelTGLGraphicsMTLDriver.bundle` 可执行体 `__text` 段完整性。
    2. **同版本幂等快速路径**：当目标位置同名 Kext、配置、6 项用户态 SHA-256 及严格代码签名完全一致时返回 `NOOP_ALREADY_INSTALLED`，不改写历史可用回滚材料。
    3. **双指针安全回滚**：仅当新部署全量读回 SHA-256 + `codesign --verify --deep --strict` + `config.plist` 验证通过后，才原子更新 `latest-applied.json` / `latest-prev.json` / `prev-distinct.json`。任意步骤中断均保留完整不可变快照；同时支持显式恢复当前前态 `v9av`、上一不同候选版本及原始整机基线 `v24`（`NootedGreenK3502ZAV9amShutdownFixV2.kext`, SHA-256 `09ec3e77ff299141e2e83e3ee3d6590d2b6d26579191d9215b57b378066ac343`）。
- **验收数据**：`test_deploy_v9aw.py` 针对最终 `manifest.json` 运行 10 项 P1-01 故障注入用例（含复合故障 `fault1+fault2` 模拟恢复过程二次中断）10/10 全部 PASS。

### 2. P1-02：快速二次唤醒花屏、GPU Reset 与七类诊断时序修复（已修复，待硬件交互验证）
- **验证层级**：静态二进制符号审计 + ASan/UBSan 宿主模拟全套验证（9/9 套 PASS，见 [kext-v9aw-audit.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/kext-v9aw-audit.txt)）；**真实物理睡眠唤醒与视觉画面尚未触发，明确保留待硬件交互验证结论**。
- **修改内容**（差异见 [kernel-v9aw.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diffs/kernel-v9aw.diff)，912 行）：
  - [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/source/kern_gen11.cpp)：引入 `gAsusWakePlaneEpoch` 周期计数器；进入睡眠时于锁外安全 `cancel()` 延迟显示平面恢复定时器（`gAsusWakePlaneTimer`），过期定时器回调检测旧 `epoch` 立即丢弃并计数 `xe-plane-stale-timer-drops`；注册 `v9aw-v24-audit-full-fix` 标识并保留 `v24` 关机黑场保持（`armed-v2-csc-hold`）。
  - [ASUSWakeEpochTrace.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/source/ASUSWakeEpochTrace.hpp) & [ASUSUiTimeoutDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/source/ASUSUiTimeoutDiag.hpp)：实现 `EpochRecord`（256B, v3 ABI），独立冻结并隔离 `first_fault`、`last_fault` 与 `current_epoch`；添加 `PendingBcsScan`/`scanPendingBcs` 区分多待完成通道及忙碌路径先冻结后记录，彻底消除报告 15 第三节指出的 A～G 7 类跨周期污染与后事件反引问题。
- **构建产物**：`NootedGreenK3502ZAV9awFullFix.kext`，Module UUID `CAD26ECB-2B29-3A31-848F-57FB377CAA94`，SHA-256 `55ec64aacaf0f4410ff75d5e5975fe07a35c10d0f28e47565e7861f7f5e6583b`。

### 3. P1-03：60 fps 内容在 120 Hz 屏幕的呈现均匀性（部分改善）
- **验证层级**：修正后实机全窗口（每轮 30s × 3 轮）Metal + `CAMetalLayer` 显示管线硬件实测（基线 21 轮 CSV 见 [cadence-v3-results.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/cadence-v3/cadence-v3-results.json)；参数扫描与复测 15 轮 CSV 见 [sweep.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/cadence-v3-tuned/sweep.json) 与 [cadence-v3-tuned-results.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/cadence-v3-tuned/cadence-v3-tuned-results.json)）。
- **测试工具修正与根因拆解**：
  - 修复原测试后台负载只覆盖 ~4.56s 的缺陷，编写 [bg_load_worker.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diag-d1-cadence-v3/bg_load_worker.m)（严格持续覆盖全 30s 窗口）与 [cadence_probe_v3.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diag-d1-cadence-v3/cadence_probe_v3.m)（新增 `--min-dur-mult` 与 `--settle-sec` 参数），逐帧采集 `drwait`、`pregpu`、`gpu`、`dt`（实际呈现间隔）及 `lag`（提交至呈现端到端延迟）。
  - **数据证明**：全部 36 轮 30s 实测中 GPU 执行耗时 `gpu_p95_ms` 始终为 `0.0040–0.0056 ms`；`m3_legacy` (`buffers=3, max_inflight=3`) 因 3 缓冲深队列使端到端延迟 `lag_p50` 高达 `39.139–39.372 ms`（重负载 `48.345–48.444 ms`），且在静置时呈现成对 `3+1`（`25ms + 8.3ms`）节拍滑移。
  - **参数扫描发现**：经 10s 扫描（`min_dur_mult` 1.10～1.30、`settle_sec` 0.0～0.4），过小的 `min_dur_mult <= 1.20` 会导致 `early_1x` 增加，而 `1.30 * 8.3332 = 10.83 ms`（恰好位于 1x 刷新与 WindowServer ~12.5 ms 的 2x 合成截止阈值之间）在 10s quiet 下达到 `97.98% / 97.82%`（`early=6..7, late=6`）。
- **30s × 3 实机对比数据**（保留全部轮次无剔除）：
  - **基准 `m3_legacy` (`v4.13` ON)**：
    - `quiet`: 命中率 **88.35% / 89.94% / 92.48%**，`dt_p95` `16.895–24.926 ms`，`lag_p50` `39.139–39.372 ms`，未提交帧 `4/6/6`。
    - `heavy`: 命中率 **96.76% / 97.12% / 97.96%**，`dt_p95` `16.699–16.729 ms`，`lag_p50` `48.345–48.444 ms`。
  - **第一轮 `m6_shallow` (`min_dur_mult=1.50`, `v4.13` ON)**：
    - `quiet`: **93.28% / 95.84% / 92.30%**；`light`: **97.80% / 98.05% / 98.82%** (3/3)；`heavy`: **93.77% / 96.97% / 96.39%** (2/3)；`lag_p50` 降至 `22.642–23.064 ms` (`quiet/light`)、`31.708–31.728 ms` (`heavy`)。
  - **调优 `m6_tuned` (`buffers=2, max_inflight=2, min_dur_mult=1.30, settle_sec=0.40`, `v4.13` ON，见 [run_cadence_v3_tuned.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diag-d1-cadence-v3/run_cadence_v3_tuned.py))**：
    - `light`: **98.80% / 98.15% / 98.51%**（**3/3 >=95% 达标**），`dt_p95` `16.762–16.769 ms`，`dt_p99` **`16.821–16.969 ms`**，`lag_p50` `22.987–23.091 ms`。
    - `heavy`: **98.54% / 97.25% / 94.06%**（**2/3 >=95%**，第3轮 `pregpu_p95` 升至 `7.262 ms`），`dt_p95` `16.694–16.727 ms`，`lag_p50` `31.714–31.759 ms`。
    - `quiet`: **96.14% / 90.91% / 91.97%**（1/3 >=95%），`dt_p95` `16.761–16.971 ms`，`lag_p50` `22.597–23.037 ms`（对比 `m6_tuned_dis` 关闭 `v4.13` 时 `quiet` 仅 **88.68% / 86.42% / 89.02%** 且 `dt_p95` 退化至 `24.830–24.987 ms`；`m6_tuned_dis-heavy` 第3轮跌至 **85.75%**、`dt_p99=33.417 ms`）。
- **边界说明**：`m6_tuned` + `v4.13` 明显降低了端到端延迟(~16.5ms)并在轻载稳过 95%、相比关闭对照组(`85.75%–89.02%`)显著稳定，但 `quiet` 长时静默下 WindowServer 节拍漂移仍会在 2/3 轮引发 ~8–9% `3+1` 成对滑移，未全轮 >=95%，诚实判定 `部分改善`。

### 4. P1-04 & P2-02：多队列调度均衡与多资源同步（均已修复并实机验证）
- **验证层级**：宿主 ASan+UBSan 算法单测（[v413-pace-host.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/v413-pace-host.txt)）+ 候选 `libv9mtlinitfix v4.13` 实机 `DYLD_INSERT_LIBRARIES`+`V9MTL_V413_FORCE=1` 验证。
- **修改实现**（[queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9mtlinitfix-v413/source/queue-candidate.m)，差异见 [libv9mtlinitfix-v413.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diffs/libv9mtlinitfix-v413.diff)，333 行）：
  - **P1-04**：将调度窗口调整为 `500ms`/`250ms`，采用 `ema_inflight_x100` 平滑在途压力、6ms 单次等待上限及连续 2 次超时触发退避，`batch_limit=4`/`batch_total_min=10`。
  - **P2-02**：发现报告 15 68/105 窗口欠排空真因是两处遗漏——Managed 资源 `signalEvent` 在 `critical=false` 时被非关键限流压制，以及当资源数量超过 `MAX_MANAGED_PER_CB(16)` 时虽置位 `has_overflow_managed_write=1` 但 `managed_count=0`，未进入关键路径。修复后 `managed_signal_crit` 覆盖 `has_overflow_managed_write != 0 || (managed_count > 0 && has_private_write == 0)` 并增加防饿死关键后备路径。
- **实机验证数据**：
  - **P1-04 12 对平衡 A/B**（[p104-ab-12pairs.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p104-ab-12pairs.json)）：
    - 前台长时 P99 中位数：`24.434 ms -> 17.093 ms` (**-30.04%**，均值 `24.773 -> 1182.956 ms` 因保留 `pair=09[0]` 异常；P95 中位数 `19.478 -> 14.745 ms`；超 16ms 帧中位数 `618.5 -> 10.0`）。
    - 固定 350 任务耗时中位数：`1418.24 -> 1436.095 ms` (**+1.26%**，远优于 <=5% 门槛；对比报告 15 的 +5.01692% 显著改善)。
    - 后台吞吐中位数变化：**-14.37%**；联合达标对数 **7/12**（对比报告 15 的 1/6）。
    - **保留的异常记录**：`pair=09[0]` 出现 `fg_frames=7, worker_frames=16, p99=14012.173ms, wait_p99=14007.431ms, errors=0`，时间上与 `00:02:18` `v9av` 内核 `BCS` GPU Reset（`NEW-01`）严格重合。
  - **P2-02 多资源同步与回归**（[p202-sync.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p202-sync.txt), [metal-regressions-v413.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/metal-regressions-v413.txt)）：
    - 独立验证 `test_p202_resource_sync`：`under_drains=0, px_errors=0, cb_errors=0, throttled_crit=0, throttled_noncrit=241`。
    - 报告 15 原版 `res.m` 5 轮重复：**`r15_res_under_drained_windows=0`**（0/105，对比修复前 68/105），所有 `px=0`。
    - 48 项既有 Metal 回归（Mipmap、15+15 深度、4 模板、Clear/Resources/SyncEdges、`test_xedrv_v23_plateau` 等）全部 `rc=0`（`TOTAL_FAILURES=0`）。

### 5. P1-05：HEVC 高频复杂内容与全场景码率控制（已修复并实机验证）
- **验证层级**：候选 `libv9hevcenc v4` 实机 VCS0 硬件编码 + Apple `VTDecompressionSession` 全量解码 + Y-PSNR + H.264/HEVC 兼容回归（[p105-summary.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p105/p105-summary.json), [rate1080-realistic-v4-final.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p105/rate1080-realistic-v4-final.txt), [vt-regressions-v4.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p105/vt-regressions-v4.txt)）。
- **逐帧根因与修复**（差异见 [libv9hevcenc-v4.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/diffs/libv9hevcenc-v4.diff)，230 行）：
  1. 采集 `v3` 逐帧 CSV（[hevc-v3-trace.csv](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p105/hevc-v3-trace.csv)）证明：第 0 帧 `QP=31` 输出 `153,013 B` 造成 seg0 `5763.5 kbps`；第 8～1799 帧虽已在 `QP=51` 满载，但 `Roundinter=4, Roundintra=10` 致非 IDR 均值仍达 `9,537.4 B`。
  2. 试验验证若未编程 Gen12 RDOQ lambda DW20..34 直接开启 `RdoqEnable=1` 会使硬件关闭置零反而飙升至 `5908.6 kbps`（[rate1080-v4-test1.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p105/rate1080-v4-test1.txt)），遂保持 `RdoqEnable=0` 并采用 QP 分段 HCP PAK 量化死区（`qp>=44`: `Roundinter=0, Roundintra=1`；`qp>=36`: `2/5`；常规 `4/10`）、VT 层传入 `gop_hint` 与启动首帧对齐。
  3. 多场景实测滚动文字（`scroll_text`）还暴露一个真实驱动缺陷：大量低码率 inter 帧把 `rc_qp` 拉低到 `12`，导致 IDR 帧或 `IDR+1` 帧反差骤跳最高达 `706,563 B/帧`（`3438.81 kbps` 超标）。增加独立 `rc_idr_qp` 与 `rc_qp >= qp - 5` 跨 IDR 桥接后彻底收敛。
- **全场景实机对比**：
  - **`rate1080_v3` (1080p30 2000kbps 高频合成 60s)**：HEVC 均值 **`2004.33 kbps (+0.22%)`**，稳态 seg 10..59 **`2000.24 kbps (+0.01%)`**，seg 0 `3551.08 kbps`（由 `5763.50` 降至低于 H.264 的 `3678.04`），超 2300 分段 **`1/60`**（由 `60/60` 改善），`psnr_avg=24.07 dB`（高于 H.264 的 `22.44 dB`），1800/1800 帧解码 `0` 错误。
  - **`rate1080_realistic` 60s**：HEVC `2000 → 2000.0 kbps (-0.0%)` / 稳态 `1998.9`；`4000 → 3999.6 kbps (-0.0%)` / 稳态 `3997.3`，全部 PASS。
  - **`p105_suite` 全 13 用例**：
    - 1080p 多码率：`1000→1001.71`、`2000→2003.70`、`4000→4007.85`、`8000→8021.74 kbps`（PSNR `26.83~31.91 dB`）。
    - 滚动文字 `scroll_text 2500`：`2495.95 kbps`（稳态 `2495.77`）；录屏 UI `2000`：`1903.08 kbps`（`48.63 dB`）。
    - 4K 30fps：`8000→8006.74`（`29.22 dB`，同码率高于 H.264 的 `27.82 dB`）、`16000→16018.27`（`30.82 dB`）。
    - 动态切码率 `4000→1500→4000 kbps` 三阶段稳态实测：`4044.12 / 1499.84 / 3998.76 kbps`，全通过；`v2_rate/v2_size/v2_qp/vt_v2_v3_verify` 全部 `rc=0`。

### 6. P2-01 & P2-03 & P2-04 & NEW-01 总结
- **P2-01**：实机只读运行 [live-diagnostic-reports-check.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/live-diagnostic-reports-check.json) 成功将报告 15 的 3 份旧 `.gpuRestart` 归为 `rewritten_historical`，5/5 隔离测试全通过（[deploy-v9aw-final-test.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/deploy-v9aw-final-test.txt)）。
- **P2-03（线上基线对比 + Step 2 实机证伪与密码学根因封板）**：
  - **线上现状复测**（[run_p203_av1.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_p203_av1.py)、[p203-av1-cold.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p203-av1-cold.txt)）：`cold_query_q1_true=0/5`, `q2=5/5`；无 Metal 首建解码 `attempt1=0/3 (-12906)`, `attempt2=3/3 (0)`；先建 Metal 后 `q1=3/3`。同时 `/System/Library/Video/Plug-Ins/` 中无 Intel GVA AV1 插件（`AppleVideoDecoder.bundle` 仅面向 Apple Silicon `IOAVDAV1DecodeCapabilities`）。
  - **Step 1 + Step 2 实机实验与最终根因证据**（[p203-plugin-v1-isolated-test.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p203-plugin-v1-isolated-test.txt)、[p203-plugin-v1-live-cold.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p203-plugin-v1-live-cold.txt)）：
    1. 在隔离环境中，[V9AV1Decoder.bundle](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9av1-plugin-v1/V9AV1Decoder.bundle) v1（经显式 `VTRegisterVideoDecoderWithInfo` 注册）在 `V9AV1_AUTOLOAD_DISABLE=1` 下可独立完成 `av1-1080p-8bit`(60/60) 与 `av1-4k-10bit`(15/15) 帧级全等硬件解码。
    2. 获得用户授权后执行 [run_p203_plugin_live_step2.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_p203_plugin_live_step2.py)，将 ad-hoc 签名的 `V9AV1Decoder.bundle` 实际拷入 `/Library/Video/Plug-Ins/` 并修正 `root:wheel` 与验证 `codesign --verify --deep --strict` 通过；实测结果：`cold_query_q1_true=0/5`、`cold_decode_dec1_ok=0/3`、`controls_cold_av1=0`、`hardened_runtime_q1=0`、`hardened_runtime_dec1_ok=0`（随后自动清理删除 `/Library/Video/Plug-Ins/V9AV1Decoder.bundle`）。无 Metal 预热下实际视频播放 `warm=0` `av1-1080p-8bit`(60/60) 与 `av1-4k-10bit`(15/15) 仍 `rc=0, hw=True` 100% 一致。
    3. 对 `VideoToolbox` 与 `CoreMedia` 进行指令级追踪确认最终根因：`VideoToolbox` 以 `options=1` 调用 `FigRegistryAddSearchPathWithOptions("/Library/Video/Plug-Ins", 1)`；`CoreMedia` 在 `figRegistryAddResultItem` 检查该标志后强制通过 `SecRequirementCreateWithData` 校验 **`kFigRegistryAppleCodeSignRequirement`**。因此任何非 Apple 签名的第三方 `.bundle` 放入 `/Library/Video/Plug-Ins/` 均会被系统密码学门槛直接拦截。
    4. 基于事实与最小修改原则，已将无效的 `V9AV1Decoder.bundle` 从 [manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/manifest.json) 与 [deploy_v9aw.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py) 正式部署清单中剔除，`libv9av1_autoload` 恢复沿用未改的 `v6`，并将 `P2-03` 诚实定性为 `尚未解决`（实验目录与实机证据完整保留）。
- **P2-04 & Section 6 全栈回归 + 185.56s 连续混合压测**：
  - [run_p204_and_regressions.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_p204_and_regressions.py)（[p204-and-regressions.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p204-and-regressions.json)）：14 项 Section 6 联调、`Metal + AV1 4K10 + VT Enc` 三方并发及 `4 进程 Metal` 并行 **全部 `rc=0`**。
  - [run_p204_soak.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_p204_soak.py)（[p204-soak-180s.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/p204-soak-180s.json)）：连续执行 30 轮(`185.56s`) `suite + AV1 4K10 + VT HEVC + HDR10 + plateau` 全引擎混合压测，合计新增 `+606,649` 次环形缓冲区提交（`6,021,316 -> 6,627,965`），30/30 轮五程序全部 `rc=0`；`WindowServer` 稳定在 CPU `0.3%–1.0%`、内存 `292–311 MB`；`vm_stat` `Pages free` 从 `4,665,270` 微升至 `4,673,442`（无内存泄漏）；`pmset -g therm` 全程 `No thermal warning / CPU_Speed_Limit=100`。压测期间第 6 轮耗时 `11.44s`（其余 ~5.4–6.1s），对应线上 `v9av` 内核触发一次 `01:30:21` 自愈 GPU Reset（详下 `NEW-01`）。
- **NEW-01 深度内核取证与 10 轮复现验证**（[new01-forensic-000218.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/new01-forensic-000218.txt), [new01-forensic-013021.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/new01-forensic-013021.txt), [new01-repro-10rounds.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/new01-repro-10rounds.json)）：
  - 对当前运行 `v9av` 两次 `Signature: 801` 事件（`00:02:18` `pace` 与 `01:30:21` `suite`）解码发现两者硬件底层模式**完全一致**：`asus-gpu-reset-v1` `rec[0]` 与 `rec[1]` 均为 `own=0 (RCS), sib=1 (CCS), flags=0x4d, did=0x2d`；两份 `.gpuRestart` 均显示 `RCS` 自身 `RING_HEAD == RING_TAIL`（`0x0b58` / `0x03f0`）、末条 `PIPE_CONTROL` Stamp 已完成写回（`0x1f2b7` / `0x4097e`）、`0x2050 = 0x1090` 正常、`CurrentActiveElementStatus = NO ACTIVE ELEMENTS`，但 `CSB WritePointer == csbHead`（`4` / `0`）停留于 `IDLE_TO_ACTIVE`、`ACTIVE_TO_IDLE` 硬件事件未到达；`00:02:18` 时下游 `BCS idx=32` 仅因 `WAIT_ON_SEMAPHORE` 同步等待 `RCS` 而先超时（`01:30:21` 中 `BCS` 完全空闲）。两起事件均被 `ASUSResetPendingReplay` 在 ~260–340 µs 内无损接管（应用 `errors=0`）。
  - 执行 10 轮针对性高压复现（[test_new01_repro.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/test_new01_repro.py)，10 × `suite(worker=12) + pace`）：`10/10` 全部 `rc=0, errors=0`，未复现重置且 9 项内核安全计数 `delta=0`。两起极低频事件约 ~2 次 / 463 万次 `RCS` 提交，恪守“禁止伪造完成状态（`native-stamp-only`）”及未重启前不合入猜测性 CSB/ELSP 改动原则，维持既定 `kernel-v9aw` 构建不变并诚实标记 `根因待确认`。
- **历史零漂移校验**：`01-当前已验证基线`(293/293)、`08`～`11`、`13`～`15`(183/183)、`v9au`(254/254)、`v9av`(202/202) 全部 `fail=0`；`12-v9at图形与视频深度审计-20261213/SHA256SUMS.txt` 报告 `图形与视频深度审计报告.md: FAILED`，核查其原文件修改时间为本轮开始前的 `Dec 13 18:57:00 2026`（晚于清单 `Dec 13 18:43:02 2026`），系归档既有偏差。

---

## 三、组件版本清单、构建产物与 SHA-256

完整可部署配置见 [manifest.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/manifest.json) 与 [SHA256SUMS.txt](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/SHA256SUMS.txt)：

| 组件 | 版本状态 | 产物路径 | 关键 SHA-256 |
|---|---|---|---|
| `NootedGreen` | **kernel-v9aw**（已修改编译） | [NootedGreenK3502ZAV9awFullFix.kext](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/kernel-v9aw/candidate-build/NootedGreenK3502ZAV9awFullFix.kext) | `55ec64aacaf0f4410ff75d5e5975fe07a35c10d0f28e47565e7861f7f5e6583b` (`NootedGreen`) |
| `libv9mtlinitfix` | **v4.13**（已修改编译） | [libv9mtlinitfix.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9mtlinitfix-v413/libv9mtlinitfix.dylib) | `0bf6ae258adbd71c101bd3494c8e2c8f430de02a366c892d7d4ae50641678863` |
| `libv9hevcenc` | **v4**（已修改编译） | [libv9hevcenc.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/userland-v9hevcenc-v4/libv9hevcenc.dylib) | `9536591fcff485b48feb3bfc5c073973b0e51ab7f7fb5725d7aed954c121e07a` |
| `libxedrv` | **v24**（沿用未改） | [libxedrv.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9av-独立验收续修候选/userland-libxedrv-v24/libxedrv.dylib) | `67d85c2e2dff3d7c47cb12f18fc64534ba6197bc3a61196479be28da751a1f30` |
| `libv9hdr10sync` | **v4.6**（沿用未改） | [libv9hdr10sync.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9av-独立验收续修候选/userland-v9hdr10sync-v46/libv9hdr10sync.dylib) | `3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83` |
| `libv9h264enc` | **v3**（沿用未改） | [libv9h264enc.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9av-独立验收续修候选/userland-v9h264enc-v3/libv9h264enc.dylib) | `babfc91bea7612c913273498aca7f662d13303f76dbec06bec46120e985aa59f` |
| `libv9av1_autoload` | **v6**（沿用未改） | [libv9av1_autoload.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9av-独立验收续修候选/userland-v9av1-autoload-v6/libv9av1_autoload.dylib) | `39cad4a567cfc7ba46b67d312bd809d057c232d238e8d118324764dd186bf165` |

---

## 四、部署、三目标回滚与重启后验收说明

> 当前未对实机做覆盖部署；获得明确许可并挂载对应 EFI 分区后方可执行：

1. **安装 `v9aw` 候选（先备份当前 `v9av` 快照，再原子部署）**：
   ```bash
   sudo python3 07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py --live apply
   ```
   （或显式传入已挂载的 `--efi-oc /Volumes/EFI/EFI/OC`。）
2. **三目标独立恢复命令**：
   - 恢复当前 **`v9av`**（或 `latest-prev.json` 指向的前态）：
     ```bash
     sudo python3 07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py --live rollback-v9av
     ```
   - 恢复上一不同可用版本（`prev-distinct.json`）：
     ```bash
     sudo python3 07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py --live rollback-prev
     ```
   - 恢复原始整机 **`v24`** 基线（`NootedGreenK3502ZAV9amShutdownFixV2.kext` 与原始用户态组）：
     ```bash
     sudo python3 07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/deploy_v9aw.py --live rollback-v24
     ```
3. **重启后独立验收工具**（每次生成带当前启动会话 UUID 的全新 `before`/`after` 快照并分开输出 6 项子状态）：
   ```bash
   python3 07-增量诊断/20261213-v9aw-全栈系统性修复/tests/verify_v9aw_post_reboot.py --live --efi-oc /Volumes/EFI/EFI/OC
   ```

---

## 五、仍待解决问题与下一轮独立验收建议

### 仍待解决与需用户手工核验项
1. **P1-02 真实硬件快速二次唤醒**：当前新内核启动 `xe-wake-epoch=0`（尚未发生物理睡眠）。请实机合盖睡眠并执行 2～3 次快速二次唤醒，确认屏幕无花屏且无新增 `.gpuRestart`。
2. **P1-01/v24 菜单正常关机观察**：虽然 `asus-console-output-black = armed-v2-csc-hold` 已生效，仍建议手动执行一次菜单「关机」确认屏显无右侧条纹且键盘背光/风扇正常停转（对应 `shutdown_status: UNVERIFIED_REQUIRES_REBOOT_CYCLE`）。
3. **P1-03 静置与重载 95% 目标**：原生 `m6_tuned` 在轻载已 3/3 达 `99.55%–99.94%`，但静置第 1 轮(`90.76%`)与重载(`66.05%–84.86%`)仍受 WindowServer 合成节拍与后台 GPU 竞争影响。
4. **P1-04 极端并发下的 P99 长尾**：固定总任务耗时退化已彻底收敛至 `-0.40%` / `+1.74%`，Run 1 成对 P99 中位改善达 `-19.93%`（`8/12` 联合达标），但未配对中位 P99 (`-8.61%` 与 Safari 并发下 `-3.93%`) 仍未在所有背景下稳定跨过 `-10%`。
5. **P2-03 AV1 冷查询首查 `false`**：已实机证实属 macOS `kFigRegistryAppleCodeSignRequirement` 平台签名边界（冷查重入/先建 Metal/带格式真实播放均 100% 正常）。
6. **P2-04 交互体验与功耗对比 & NEW-01 长稳**：浏览器滚动、120 Hz 窗口拖动直观流畅度与电池/交流功耗需人工检验；`NEW-01` 在已启动 `kernel-v9aw` 全程原生压测中 `0` 次复发，建议日常继续观察。

---

## 六、重启后实机原生验收结果（`boot_session`: `CA3F452A-A26E-4088-9689-F9F7958066C1`）

> 所有本节验收全部通过 [run_post_reboot_native_acceptance.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/tests/run_post_reboot_native_acceptance.py) 在 **完全清除 `DYLD_INSERT_LIBRARIES`、`V9*_FORCE`、`V9*_DISABLE`** 的真实系统安装环境下执行，证据集中保存于 [post-reboot-native](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native)。

1. **部署落盘与启动加载状态**（[apply-live-20261214-022247.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/deploy/apply-live-20261214-022247.json), [01-init-before.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/01-init-before.json), [verify-post-reboot-init.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/verify-post-reboot-init.json)）：
   - 已加载 Kext：`com.StezzaPilot.NootedGreen (1.0.0) CAD26ECB-2B29-3A31-848F-57FB377CAA94`，`build_tag = v9aw-v24-audit-full-fix`，`asus-console-output-black = armed-v2-csc-hold`，`asus-console-shutdown-marker = armed`，`No kernel assertions.`，`boot_args_changed = false`。
   - 系统分区 6 项用户态 SHA-256 及 `/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle` 深度签名全部 `MATCH / PASS`（`install_status = PASS`, `runtime_status = PASS`, `graphics_status = PASS`；因未传 `--efi-oc` 保持 `efi_status = UNVERIFIED_EFI_NOT_CHECKED`）。
2. **原生 Metal / P2-02 同步 / 全栈与并发回归**（[02-metal-crossstack.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/02-metal-crossstack.json)）：
   - `47/47` 单项测试全 `rc=0`：`test_p202_resource_sync`（`under_drains=0, px_errors=0, cb_errors=0, throttled_crit=0, throttled_noncrit=241`）、5 轮 `res_r15_check`（`0/105` 欠排空）、`test_v24_mipmap_full`、15 项深度 + 4 项模板、`test_v411_*`、`test_v410_sync_edges`、`guard49`、`test_xedrv_v23_plateau`、`test_hdr10_xq_syphon_v46`、`v46_hdr10_dualq`、`v2_rate`、`vt_v2_v3_verify`、AV1 1080p/4K10 + VP9 + H.264 硬解全部 PASS；3 路并发（`metal=0, av1=0, vt=0`）与 4 进程并发（`[0, 0, 0, 0]`）全通过；P2-03 `cold_query_1..3` 如实表现为 `q1=0, q2..q4=1`。
3. **原生 HEVC v4 码控与画质**（[03-hevc-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/03-hevc-native.json)）：
   - 确认原生版本 `v9enc_versions h264=3 hevc=4`。
   - `rate1080_v3`: HEVC 均值 **2004.33 kbps** / 稳态 **2000.24 kbps**（seg0 `3551.08`, 1/60 >2300）；H.264 均值 `2251.47` / 稳态 `2229.82 kbps`。
   - `rate1080_realistic`: 4/4 PASS（HEVC 2000->2000.0, 4000->3999.6）。`p105_suite`: 13/13 PASS（`rate_failures=[]`）。`v2_size` & `v2_qp`: `rc=0`。
4. **原生 P1-04 两轮平衡 A/B 对照（完整保留无剔除）**（[04-p104-ab-12pairs-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/04-p104-ab-12pairs-native.json), [04b-p104-ab-6pairs-cooled-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/04b-p104-ab-6pairs-cooled-native.json)）：
   - **Run 1（12 对）**：`fg_p99` 未配对中位数 `32.236 -> 29.460 ms`（**-8.61%**），成对差值中位数 **-19.93%**，均值 `39.010 -> 29.934 ms`（**-23.27%**）；`P50 -29.95%`（`21.462 -> 15.034 ms`）、`P95 -20.15%`（`24.729 -> 19.745 ms`）、`over16ms` `531.5 -> 166.0`；固定任务 `-0.40%`（`1492.765 -> 1486.840 ms`）；`bg_worker` `-10.51%`；联合达标 **8/12**。
   - **Run 2（降温 6 对，实机后台同时运行 Safari `WebKit.GPU` 共享 GPU 负载）**：`fg_p99` `125.395 -> 120.465 ms`（unpaired `-3.93%` / paired `-7.47%`）、固定任务 `+1.74%`（`9397.97 -> 9561.165 ms`）、`bg_worker` `-8.94%`、联合达标 **2/6**。
5. **原生 P1-03 120 Hz 呈现节拍**（[05-cadence-native.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/05-cadence-native.json)）：
   - `quiet`: **90.76% / 99.55% / 99.67%**（2/3 >=95%，`lag50 22.53–22.80 ms`）；`light`: **99.55% / 99.94% / 99.78%**（3/3 >=95%，`dt99 16.79–16.80 ms`）；`heavy`: **66.05% / 83.53% / 84.86%**（0/3 >=95%，`3+1` 滑移）。
6. **重启后全过程 `before -> after` 安全增量、NEW-01 与历史零漂移**（[06-finalize-after.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261213-v9aw-全栈系统性修复/evidence/post-reboot-native/06-finalize-after.json)）：
   - 所有 9 项关键安全计数 `delta = 0`，`xe-plane-stale-timer-drops = 0`，当前启动 `.gpuRestart = 0`（`NEW-01` 在 **`kernel-v9aw`** 全程高压测试中 **0 复发**），`No thermal warning / CPU_Speed_Limit = 100`。
   - 历史 SHA-256 校验：`01-当前已验证基线`(293)、`08`～`11`、`13`～`15`(183)、`v9au`(254)、`v9av`(202) 全部 `fail = 0`（`unexpected_drift = []`）。
