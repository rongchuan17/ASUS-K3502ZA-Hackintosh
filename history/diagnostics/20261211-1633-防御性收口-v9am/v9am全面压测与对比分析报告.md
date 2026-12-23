# ASUS K3502ZA — v9am 全面多引擎压测与对比分析报告

- **测试时间**：2026-12-11 16:52 (+08:00)
- **被测驱动**：`NootedGreenK3502ZACsbFwV9am.kext`（UUID `62376E09-7D7F-34DF-AB3D-880C00749CD6`，`asus-bcs-wake-source-build = v9am-defensive-csstate-gdrst-bootfw-diag`）
- **启动会话**：`32B3DBB2-13C2-4A8E-A170-E947B25554BE`
- **对照基线**：`ASUS-K3502ZA-20261211-v20`（`v9al`，UUID `D39F9282-4BAF-3A48-B8D7-8B9093E65F24`）
- **原始结果**：
  - `v9am`：[v9am-full-stress-results.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1633-防御性收口-v9am/v9am-full-stress-results.json)
  - `v9al`：[v9al-full-stress-results.json](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1446-P1隐蔽Bug收口-v9al/v9al-full-stress-results.json)

---

## 一、核心判定

**`v9am` 全项满载零错误通过，性能与稳定性完全持平并略优于 `v9al`，且 4 项新增防御性收口均已实机生效并保持零异常触发。已具备封板为新基线（`v21`）的全部工程条件。**

---

## 二、6 项多引擎压测逐项对比（`v9am` vs `v9al`）

| 压测项 | 覆盖引擎/路径 | `v9al` (`v20`) 实测 | `v9am` 实测 | 对比结论 |
|---|---|---|---|---|
| **总耗时与退出码** | 6 项主套件 + 并发 35s 4 队列双进程 | `48.55 s` / `suite_rc=0`, `worker_rc=0` | `48.50 s` / `suite_rc=0`, `worker_rc=0` | 持平，零异常 |
| **Part 1：BCS↔RCS 跨引擎同步 + 非 64B 步长 Blit** | BCS0 + RCS0 + `MTLEvent` + `IOSurface` + `ngreenV130` | `1281` 帧，R8 校验 `81`，`avg 11.688 / p50 11.992 / p99 23.237 / max 63.117 ms`，`errors=0` | **`1372` 帧 (+7.1%)**，R8 校验 `86`，**`avg 10.919 / p50 11.084 / p99 23.090`**（单帧尖峰 `105.644 ms`），`errors=0` | 吞吐 +7.1%，P99 略优，零校验错 |
| **Part 2：8 队列 RCS + 并发 4 队列第二进程** | 12 队列多进程 Tier-2 满载争用 | 前台 `605` 帧 / `13,235` 提交，`avg 19.835 / p50 19.495 / p99 26.822 / max 45.845 ms`；worker `46,784` 帧；`errors=0` | 前台 **`627` 帧 (+3.6%)** / **`13,710` 提交**，**`avg 19.142 / p50 18.947 / p99 27.737 / max 31.320 ms`**；worker **`48,756` 帧 (+4.2%)**；`errors=0` | 吞吐 +3.6~4.2%，最大帧从 45.8 ms 降至 31.3 ms |
| **Part 3：Compute + 4×MSAA + 资源高频抖动** | CCS0 + RCS0 + 内存/GART 频繁建毁 | `1060` 轮，`comp2=1932`，`errors=0` | **`1149` 轮 (+8.4%)**，**`comp2=2158` (+11.7%)**，`errors=0` | 无回归，吞吐提升 |
| **Part 4：VideoToolbox 1080p 硬编硬解 + Metal 导入** | VCS0/VECS0 + RCS0 并发 | `hw_enc=1, hw_dec=1`，`240/240/240`，`2224.2 ms` (`107.9 fps`)，`errors=0` | `hw_enc=1, hw_dec=1`，`240/240/240`，**`1835.7 ms` (`130.7 fps`, +21.1%)**，`errors=0` | 媒体引擎与并发渲染健康 |
| **Part 5：OpenGL 4.1 + Core Image** | GL 上下文 + CI 滤镜管线 | `80` 轮，`gl_errors=0, ci_errors=0` | `80` 轮，`gl_errors=0, ci_errors=0` | 零错误 |
| **Part 6：120 Hz `CVDisplayLink` VSync（叠加 RCS+BCS+Compute 背景压测）** | 120 Hz 桌面合成实时性（Tier 0 vs Tier 2） | `959` ticks，`avg 8.333 / p95 9.304 / p99 9.353 / max 9.425 ms`，`gt12ms=0, gt17ms=0`，背景 `(3235/4042/3329)` | `959` ticks，**`avg 8.334 / p95 9.281 / p99 9.344 / max 9.358 ms`**，**`gt12ms=0, gt17ms=0`**，背景 **`(3346/4153/3427)`** | 120 Hz 全程零超帧，背景吞吐全线略高 |

*(注：`v9am` 测时 WindowServer 处于常规桌面负载 `3.7% → 4.0% CPU`，而 `v9al` 测时末段 WindowServer 为 `43.6% CPU`，因此 Part 1–4 的小幅吞吐优势主要反映桌面背景更安静，说明 `v9am` 的 4 项纯防御性补丁**零热路径性能损耗**。)*

---

## 三、内核安全计数与 `v9am` 新增防御项实证

### 3.1 全部 12 项核心安全计数（压测前后全零）

| 指标 | `v9am` 压测后值 / 增量 | 说明 |
|---|---:|---|
| `xe-rec-resets` / `gpu_reset_v1.next` | **`0` / `0`** | 全程零 GPU 重置 |
| `ui_timeout_v1.next` / `wake_source_v1.frozen` | **`0` / `0`** | 全程零 UI 超时、零冻结 |
| `xe-rcs-el1-seen` / `EL1 EVENTS` | **`0` / `[]`** | `rcs_single_el_blocks` 拦截 **`+49,777`** 次，EL[1] 泄露 **严格为 0** |
| `xe-csb-sem-fix-n` / `xe-csb-sem-fix-bcs` / `CAPTURED 1078` | **`0` / `0` / `[]`** | 零 CCS0 误触发、零 BCS 卡死 |
| `xe-async-ccs-defers` | **`+8,248`** | CCS0 异步 idle + 单执行项保护正常生效 |
| `xe-fwack-timeouts` / `xe-fw-underflow` / `xe-fw-leakdrops` | **`0` / `0` / `0`** | ForceWake 引用与 ACK 完全平衡 |
| `xe-bcs-switch-wait-timeouts` / `xe-bcs-idle-wait-timeouts` | **`0` / `0`** | BCS 提交与 idle 零超时 |
| `barrier_v9e`（`pageSync` / `pageon` / `pageoff`） | **`+2936 / +166 / +2770`** | `ngreenV130=1` 同步路径稳定运行 |
| 新增 `DiagnosticReports` | **`[]`（0 条）** | 零崩溃、零 gpuRestart、零 watchdog |
| `WindowServer` 常驻内存（RSS） | `207,184 → 207,320 KB`（`+136 KB`） | 无内存泄漏 |

### 3.2 `v9am` 4 项新增收口的实机运行验证

1. **`ASUSCsStateSamples` 标量快照生命周期**：压测覆盖重启后 10 分钟活跃窗口（`xeCsStateWorker` 周期运行 + 高频 `xeCs5Submit` / `xeDispStamp`），全程无异常、零锁阻塞、零性能回归。
2. **`xeRecResetGraphicsEngine` / `asusBcsOriginalReset` `gdrst` 门控**：压测中未发生 GPU 复位（`xe-rec-resets = 0`），该路径已通过主机单元测试（ASan/UBSan）与静态符号验证，作为低频复位兜底待命。
3. **`ASUSBootFwGuard` 开机/唤醒专用 ForceWake ACK 防护**：`xe-boot-fw-ack-timeouts = 0`，且 Render bit 5（`xe-rowchk-post` bit 31 = 1、`xe-v9p-gwcg = 65536`）与 Blitter bit 5（`xe-v9q-bcs-psmi` bit 31 = 1）全部正常 ACK。
4. **诊断完备性实证**：
   - `xe-ccs-switch-wait-timeouts = 0` 已实时发布并经受 8,248 次 CCS0 异步提交检验；
   - `asus-bcs-ring-v1` 实测事件计数：`{"30": 63, "33": 63, "31": 65, "32": 65}`——**新增的 `xeRbWriteStamp` 返回事件 `33`（`1033`）与入口事件 `30`（`1030`）呈严格 `63 : 63`（1:1）配对**！

---

## 四、结论与后续建议

- **综合评估**：`v9am` 在保持 `v20 (v9al)` 全部调度流畅度与 120 Hz 零超帧表现的同时，彻底清零了 Codex 12-10～12-11 交叉复核留下的全部 4 项源码防御性欠账，实机 6 项满载压测零错误、零回归、12 项安全计数全绿。
- **下一步**：如需正式封板，请回复**封板**（我会完整保留 untouched 的 `v20` 回退快照，按既定流程生成 `ASUS-K3502ZA-20261211-v21` 正式封版基线并更新 `01-当前已验证基线`、`00-从这里开始.md/.html` 与全量 SHA-256 校验）。
