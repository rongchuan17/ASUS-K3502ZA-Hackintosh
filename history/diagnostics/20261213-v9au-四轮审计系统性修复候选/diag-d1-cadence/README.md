# P1-D1 60fps@120Hz 呈现节奏诊断与相位对齐验证

## 1. 根因定位结论

1. **非用户态钩子引入的回退**：对比实机 (`v4.10+v4.5`)、禁用双钩子 (`V9MTL_INITFIX_DISABLE=1 V9HDR10_SYNC_DISABLE=1`) 与候选栈 (`libxedrv v24 + libv9mtlinitfix v4.11 + libv9hdr10sync v4.6`)：
   - 禁用 `v9mtlinitfix` 时，第 13 轮 `present.m` 的 `120fps_direct` P50 `tick->shown` 从 `20.256 ms` 恶化至 **`37.456 ms`**（P95 达 `78.840 ms`，且多队列/CI 阶段未能在 3s 窗口内完成全部提交与呈现）。
   - 在无额外后台负载的单队列 `cadence_probe.m` 下，三种配置在远离合成边界时两周期（16.667 ms）命中率均达 **96.10%–98.70%**；而在 `candidate_X24_V411_V46` 下的第 13 轮 `present.m` 中，`60fps_direct` 达 **98.59%**（140/142 间隙）、`60fps_with_ci`（1080p 后台 CoreImage 模糊）达 **97.20%**（139/143 间隙）。
2. **长短帧交替（1-3 刷新周期跳变）的真实机制**：
   - 在 `4_tick_plus_1_5_period`（主动将 `presentDrawable:atTime:` 提交到 `tick + 1.5 * 8.333ms ≈ +12.5 ms`）时，三种配置同时崩溃为 **37.42%–47.66%** 的两周期命中率（大量 `1` 周期 `8.33ms` 与 `3` 周期 `25.0ms` 交替，P99 达 `33.32–33.36 ms`），与第 13 轮审计报告的 `26.7%–42.6%` 交替特征完全一致。
   - 原因在于 WindowServer 在 120Hz 面板上的合成截至相位落在固定模 `8.333 ms` 网格上：当 60fps 提交/目标时刻落在该边界附近（`±0.5 ms` 抖动跨界）时，奇数帧提前一周期（1 vsync）且下一帧延后（3 vsyncs）形成 1-3 锯齿交替。

## 2. 应用层缓解方案验证（不靠多缓冲排队）

使用 `cadence_probe.m` 模式 2（首帧后根据实测 `CAMetalDrawable.presentedTime` 建立 `mod 8.333ms` 相位原点，后续以 `phaseGridOrigin + k * (2 * period) - 1.5ms` 锁定 WindowServer 合成窗口）：

| 测试场景 | 配置 | 两周期命中率 (16.67 ms) | 分布 (1/2/3 周期) | 均值 (ms) | tick->shown P50 (ms) |
|---|---|---:|---|---:|---:|
| `cadence_probe` A/B 模式 2 | `candidate_X24_V411_V46` | **98.70%** | 1 / 152 / 1 | 16.667 | 20.402 |
| `cadence_probe` 10s 轮 0 | `candidate_X24_V411_V46` | **97.15%** | 8 / 546 / 8 | 16.666 | 20.134 |
| `cadence_probe` 10s 轮 1 | `candidate_X24_V411_V46` | **97.15%** | 8 / 546 / 8 | 16.666 | 20.533 |
| `cadence_probe` 10s 轮 2 | `candidate_X24_V411_V46` | **96.80%** | 9 / 544 / 9 | 16.666 | 20.611 |

- 全部四项均为 `done == n`、`handlers == n`、`nil == 0`，连续 3 轮 10s 均稳定高于第 13 轮报告的 **95%** 门槛。
- 驱动层不建议伪造或篡改 `presentedTime`，应由对 60fps 节奏敏感的视频播放器/渲染引擎在 120Hz 面板上采用基于 `presentedTime` 回授的 2-vsync 相位锁定呈现，或评估双缓冲/交易呈现策略。

## 3. 复现文件

- 源码与测试运行器：[cadence_probe.m](cadence_probe.m) · [present.m](present.m) · [run_d1_ab.py](run_d1_ab.py)
- 完整实测数据：[d1-cadence-ab.json](../evidence/d1-cadence-ab.json)
