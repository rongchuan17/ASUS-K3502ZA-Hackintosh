# ASUS K3502ZA · 双槽 `EL0+EL1`（关闭 `rcs_single_el` / `single_el`）在线实测对比

> 测试时间：2026-12-17 11:29–11:32 · 基线系统：v25 去噪日用版（Boot Session `36EF249F-0E01-425F-9E5C-1DFBB110576A`，全程未改动 EFI、未重启，测试结束后已自动恢复 `single_el=1, rcs_single_el=1, async_idle=1` 并通过 `224/health.py` 全项复核）。

## 1. 测试方法
- 在同一台机、同一启动会话、相同 120 Hz 内屏下，先后运行完全一致的两段重负载并发组合：
  1. **120 Hz 并发呈现段**：前台 `224/present scroll`（480 帧）同时叠加 2 个独立进程 `worker`（各自持续提交 RCS 渲染 + BCS 填充 + CCS 计算），共 4 个独立硬件上下文并发争抢 ExecList。
  2. **3 进程 6 秒高并发爆发段**：3 个独立 `worker` 进程同时饱和提交 RCS + BCS + CCS，高频触发多上下文切换。
- 对照组：`single_el=1, rcs_single_el=1, async_idle=1`（v25 默认，期间拦截 `47,814` 次 `EL1` 打包）。
- 实验组：通过带 40 秒保险自动恢复的 [admin_window.sh](admin_window.sh) 在线切换 `single_el=0, rcs_single_el=0`（保留 `async_idle=1` 与 `-disablegfxpreemption`），期间 `single_el_blocks = 0`（完全放开双槽 `EL0+EL1` 打包）。

## 2. 实测数据对比

| 指标 | v25 默认单槽 (`single_el=1, rcs_single_el=1`) | 放开双槽 (`single_el=0, rcs_single_el=0`) | 双槽相对单槽变化 |
|---|---:|---:|---|
| 提交规模（RCS / CCS / BCS） | 47,810 / 11,552 / 817 | 44,404 / 10,576 / 1,299 | 相同重并发量级 |
| `rcs_single_el_blocks` 增量 | 47,814 | 0 | 双槽已真实放开 |
| **120 Hz 呈现 FPS** | **119.149 FPS** | 117.754 FPS | **−1.395 FPS（变慢）** |
| **120 Hz 帧间隔 P99** | **8.367 ms** | 16.671 ms | **翻倍（+8.30 ms，恶化）** |
| **>12 ms 掉帧数** | **3 / 419 (0.72%)** | 8 / 419 (1.91%) | **增加 2.7×（恶化）** |
| Drawable Acquire P99 | **6.320 ms** | 13.437 ms | **+113%（恶化）** |
| Present CB `commitToComplete` P99 | **1.140 ms** | 2.061 ms | **+81%（恶化）** |
| 伴随呈现 2×Worker 吞吐 | **16,522 batches** | 16,372 batches | −0.9% |
| 伴随呈现 Worker P99 / Max 延迟 | **1.62–1.84 ms / 56.96 ms** | 2.25–2.34 ms / **123.37 ms** | **P99 +35%，长尾翻倍** |
| **3×Worker 并发爆发 6s 总吞吐** | **29,680 batches** | 25,921 batches | **−12.7%（吞吐明显下跌）** |
| **3×Worker 并发爆发 P99 / Max** | **1.065–1.088 ms / 7.1–13.0 ms** | 1.870–2.106 ms / 11.9–27.6 ms | **P99 +85%，Max 翻倍** |
| GPU 重置 / 超时 / `.gpuRestart` | **0 / 0 / 0** | **0 / 0 / 0** | 短期均未触发重置 |

## 3. 根因分析与结论
1. **稳定性表现**：在仍保留 `async_idle=1` 与 `-disablegfxpreemption` 兜底、并叠满 v25 的 12 月底层修复后，短时放开 `EL0+EL1` 并未立刻引发 `Signature: 813` GPU 重置（0 重置、0 超时、内核日志无 `CSBS`/异常告警）。
2. **性能却全面显著回退**：放开双槽后，**120 Hz P99 翻倍（8.37→16.67 ms）、掉帧数增加 2.7 倍、后台长尾飙至 123 ms、3 进程并发爆发吞吐直接下跌 12.7%、P99 延迟上涨 85%**。
3. **原因清晰**：`rcs_single_el=1` 不仅阻止了 ADL-P 上代价高昂的硬件 `ELEMENT_SWITCH` 切换，还提供了严格的“高优桌面优先 + 单槽快速让位”机制；一旦放开双槽，在 `async_idle=1` 和无硬件抢占下，高优渲染必须等 `EL0 + EL1` 两个上下文都排空才能上台，直接造成双倍队头阻塞。
4. **结论**：**保留 `rcs_single_el=1, single_el=1` 不是妥协，而是实测既更快（+12.7% 多进程吞吐、P99 减半）又更稳的最优解。**

## 4. 原始数据
- [基线单槽明细](baseline_single_el/summary.json)
- [放开双槽明细](test_dual_el/summary.json)
