# ASUS K3502ZA · 实验 1（`-ngreennoelsqidle`，无忙等非串行）实测对比与结论

> 测试时间：2026-12-17 13:25–13:27 · U 盘外置引导 Boot Session `B9F19A39-517D-4FE3-8D53-4395D51E151B`  
> 内核驱动：`NootedGreenK3502ZAV25Clean.kext`（`v25-v9bf3-bcs5-ctx2`，UUID `4DA38511-F43B-3AA6-80CD-AAC38385F06C`）  
> 实验变量：仅将 `-ngreenasyncidle` 替换为 `-ngreennoelsqidle`（保留 `-disablegfxpreemption` 及全部其余 20 项启动参数；`async_idle=0, single_el=0, rcs_single_el=0, idleW=0`）。内置盘 `disk0s10` 与 `01-当前已验证基线/` 未作任何修改。

## 1. 四组同口径实测对比（A / B0 / B1 / Exp1）

| 指标 | A. v25 默认单槽 (`async_idle=1, single_el=1`) | B0. 半放开双槽 (`async_idle=1, single_el=0`) | B1. 关闭 async_idle 忙等 (`async_idle=0, idleW=1`) | **Exp1. 无忙等非串行 (`-ngreennoelsqidle`, `idleW=0`)** |
|---|---:|---:|---:|---:|
| 提交规模（RCS / CCS / BCS） | 47,810 / 11,552 / 817 | 44,404 / 10,576 / 1,299 | 43,709 / 10,491 / 721 | **47,817 / 11,565 / 967** |
| **120 Hz 呈现 FPS** | **119.149** | 117.754 | 119.716 | 118.865（−0.28 FPS） |
| **120 Hz 帧间隔 P99** | **8.367 ms** | 16.671 ms | 8.363 ms | 8.430 ms（+0.06 ms） |
| **>12 ms 掉帧数** | **3 / 419 (0.72%)** | 8 / 419 (1.91%) | 1 / 419 (0.24%) | 4 / 419 (0.95%) |
| Drawable Acquire P99 / Max | **6.319 / 13.598 ms** | 13.437 / — | 0.125 / — | 6.522 / **22.275 ms** |
| Present `commitToComplete` P99 / Max | 1.140 / 10.004 ms | 2.061 / — | — | **0.710 / 1.024 ms** |
| Present `tickToShow` P99 / Max | **37.506 / 45.799 ms** | 45.784 / — | 20.826 / — | **45.329 / 54.040 ms**（↑7.8 ms） |
| **伴随呈现 2×Worker 吞吐 / Max** | 16,522 / 56.958 ms | 16,372 / 123.368 ms | 17,446 / 22.378 ms | **18,503 (+12.0%) / 26.005 ms** |
| 伴随呈现 2×Worker P50 / P99 | 0.473 / 1.841 ms | — / 2.34 ms | — | **0.438 / 1.068 ms** |
| **3×Worker 6s 爆发总吞吐** | **29,680 (+0.0%)** | 25,921 (−12.7%) | 24,512 (−17.4%) | **27,749 (−6.5%，比 B1 +13.2%)** |
| 3×Worker P50 / P99 / Max | 0.614 / 1.088 / **12.977 ms** | 0.631 / 2.106 / 27.589 ms | 0.703 / 1.191 / 11.190 ms | **0.608 / 1.008** / **20.363 ms** |
| `async_defers` / `hw_waits` | 80,580 / 1 | 68,751 / 0 | 0 / 0 | 0 / 0 |
| GPU 重置 / 超时 / 本次 `.gpuRestart` | **0 / 0 / 0** | **0 / 0 / 0** | **0 / 0 / 0** | **0 / 0 / 0** |
| 最高温度 (°C) | 93 | 93 | 93 | 93 |

> 注：以上 Exp1 主表数据来自完整未中断的 Run 1（[runs/exp1_132524/summary.json](runs/exp1_132524/summary.json)）。

## 2. 复测（Run 2）与底层稳定信号观察

紧接 Run 1 后在 `13:27` 执行的复测（[runs/exp1_132732/summary.json](runs/exp1_132732/summary.json)）暴露出两个关键信号：

1. **BCS CSB 信号量竞态开始露头（`csb-sem-fix-bcs = 1`）**：
   - 在 Run 1 结束（`13:25:39`）到 Run 2 开始（`13:27:32`）的短短 2 分钟普通桌面活动期间（全机累计仅约 21,010 次 BCS 提交），`debug.xepm.csb_sem_fix_bcs` 从 `0` 跳升至 **`1`**（`health.py` 记录 `notes: ['csb-sem-fix-bcs']`）。
   - 原因已在源码（`kern_gen11.cpp:3887–3911`）证实：`-ngreennoelsqidle` 将 `idleW` 置为 `0` 后，在去掉 `async_idle` 串行的同时，也顺带关闭了 BCS 的 `IDLW` 硬件静默等待保护（`bcsIdleOn` 分支被 `idleW == 1` 挡掉），使得 BCS 在极短时间内就撞上了 CSB 竞态，靠 `v9z` 信号量修复兜底才未酿成挂死/重置；作为对比，v25 默认基线在 41 万+ BCS 提交下该计数始终为 **`0`**。
2. **热边界提前触顶（`94 °C` 触发保护中止）与长尾抖动**：
   - Run 2 在 Part 1（120 Hz 呈现 + 2×Worker）即触及 `94 °C` 触发安全保护中止（2×Worker Max 延迟达 `79.985 ms`）。
   - 全程两轮累计 **91,351 次 RCS / 16,907 次 CCS / 21,010 次 BCS** 提交期间，v25 底层修复顶住了压力：**0 GPU 重置、0 超时、0 本次启动 `.gpuRestart`**（历史目录内 22 份 `.gpuRestart` 均为 12-10 至 12-16 留存文件，无 12-17 新增）。

## 3. 机制拆解与结论

1. **回答最初的问题（去掉忙等能否提升 3 进程重并发吞吐？）**：
   - **能显著超过 B1（忙等自旋），但仍然赢不了 A（v25 默认单槽 `async_idle=1, single_el=1`）**：
     - 去掉 `xePrepSubmit` 的 `IODelay(5) + 10 µs` 忙等后，3 进程 6 秒爆发总吞吐确实从 B1 的 `24,512`（−17.4%）大涨 **+13.2%** 回到 **`27,749`**，且 P50/P99 降到 `0.608 / 1.008 ms`；
     - **但相比 v25 默认单槽的 `29,680` 依然低 −6.5%**，且 Max 长尾从 `12.98 ms` 扩至 `20.36 ms`。
   - **唯一占优的场景**：在“前台 120 Hz 呈现 + 后台 2×Worker”的中等混合负载下，Exp1 少了 `async_idle` 推迟开销，2×Worker 吞吐比 v25 默认高 **+12.0%**（`18,503 vs 16,522`），`commitToComplete` P99 降至 `0.710 ms`；但代价是前台呈现 `tickToShow` P99 从 `37.51 ms` 恶化到 **`45.33 ms`**（+7.8 ms）、Acquire Max 涨至 `22.27 ms`（失去高优桌面优先权，后台抢占了前台的显示管线）。
2. **最终结论**：
   - **不建议将 `-ngreennoelsqidle`（关闭 `async_idle`）合入日用基线 v25**。
   - **v25 默认配置（`-ngreenasyncidle` + `single_el=1` + `rcs_single_el=1` + `-disablegfxpreemption`）在最关键的三项核心指标上依然全面胜出**：
     - 3 进程重并发极限吞吐最高（`29,680` vs `27,749`，**+7.0%**）；
     - 120 Hz 桌面呈现最跟手、掉帧更少（`tickToShow` P99 `37.51 ms` vs `45.33 ms`，119.15 vs 118.87 FPS）；
     - 长期稳定性裕度显著更高（BCS 0 次触发 `csb_sem_fix_bcs`，而 Exp1 仅 4 分钟/2 万次 BCS 即触发 1 次兜底救援）。

## 4. 原始证据
- 完整压测 Run 1：[runs/exp1_132524/summary.json](runs/exp1_132524/summary.json)
- 复测 Run 2（热中止 + `csb-sem-fix-bcs=1`）：[runs/exp1_132732/summary.json](runs/exp1_132732/summary.json)
- 配置差异与校验：[exp1-config.diff](exp1-config.diff) · [ocvalidate-exp1.log](ocvalidate-exp1.log) · [usb-deploy-verify.json](usb-deploy-verify.json)
