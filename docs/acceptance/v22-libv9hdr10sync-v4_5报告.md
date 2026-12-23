# `libv9hdr10sync.dylib` (`v4.5-hotpath-cache`) 热路径优化与验证报告

- **时间**：2026-12-11 18:49 (+08:00)
- **工作目录**：`07-增量诊断/20261211-1837-libv9hdr10sync热路径优化-v4_5/`
- **基线来源**：线上 `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib` (`4.4-exfix`, SHA-256 `f8a3de647166cfd9925c7a712891e515cf7f9e272157c578224784a230c723bb`) 对应源码 `07-增量诊断/20261210-143225-显卡与系统多维度复审/incident-repair/userlib-exception-v2/source/v9hdr10sync_v4_4.m`
- **当前状态**：**候选库已完成编译、严格签名、A/B 压测及全套回归验证，尚未替换线上 `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib`。**

## 1. 构建与链接校验

| 项目 | 线上 `v4.4-exfix` | 候选 `v4.5-hotpath-cache` |
|---|---|---|
| 源码 SHA-256 | — | `71b6d29fcd16759f78864dc65e4844bdffd355e6a93279efa998e3022523c0b0` |
| 二进制 SHA-256 | `f8a3de647166cfd9925c7a712891e515cf7f9e272157c578224784a230c723bb` | `457159cae88eba1b8d0506f93b1070cc19ee0a429fe3f103c2da6820539c8df6` |
| 编译选项 | `-O2 -g -fblocks` | `-O2 -g -Wall -Wextra -Werror -fno-objc-arc`（**零警告**） |
| `install_name` | 误指向工作区构建路径 | `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib` |
| 签名校验 | ad-hoc 随机 ID | `codesign --verify --strict` 通过，ID `org.local.k3502za.v9hdr10sync` |
| 链接依赖 | 误直接链接 `OpenGL.framework` 与 `QuartzCore.framework` | 仅 `Foundation` / `Metal` / `IOSurface` / `CoreFoundation`（**零 OpenGL/QuartzCore 依赖**） |

## 2. 零语义变更热路径优化摘要（见 `v4_4-to-v4_5.diff`）

1. **用户态 commpage 纪元缓存替代热路径 `getenv`/`clock_gettime`/`access`**：
   - 使用 `clock_gettime_nsec_np(CLOCK_UPTIME_RAW_APPROX) >> 31`（~2.15 s 窗口，x86_64 macOS 纯用户态 commpage 读，零系统调用）+ 原子 `ACQUIRE/RELEASE` 纪元校验 + 冷路径 `g_live_flag_lock` 单线程刷新（消除多线程每秒 9 次 `access()` 惊群及 `is_forced_env()` 每次调用重复 `3× getenv()`/`2× access()`）。
   - `WindowServer`/`loginwindow` 合成器模式下冷路径仅检查 `hdr10-sync-disable`/`debug` 3 个文件。
2. **单次内联纹理探针 `inspect_texture_sids` + 冷路径拆分 `inspect_iosurface_sids_slow`**：
   - 将 6 个纹理绑定 hook（`setTexture`/`setTextures`/`setFragmentTexture`/`setFragmentTextures`/`setVertexTexture`/`setVertexTextures`）中重复调用的 `texture_hdr10_sid()` + `texture_xq_sid()` 合并为单次探针，并将非 IOSurface 快路径以 `always_inline` 内联进 hook（反汇编确认 `_hook_re_setFragTex` 非 IOSurface 路径仅一次 `object_getClass` + 一次 `objc_msgSend(iosurface)` 后立即返回）。
3. **空队列无锁快路径（`g_pending_count == 0` / `g_flight_count == 0`）**：
   - 新增原子计数器 `g_flight_count`（与 `g_flights` 在 `g_lock` 内严格同步维护）。
   - `hook_cb_commit` 在 `g_pending_count == 0` 时直接跳过 `is_live_disabled_slow`、`objc_msgSend(commandQueue)` 与 `g_lock` 进入 `@try/@finally` 原生提交（反汇编确认热路径仅 11 条指令，直接覆盖 `WindowServer` 与所有 Private Metal 命令缓冲区）。
   - `take_pending_cb`、`take_pending_submit`、`clear_flights_identity`（每次 `MTLCommandBuffer/MTLCommandQueue dealloc`）、`complete_flight`、`publish_flight` 全部接入无锁快路径，且仅在实际移除节点时才执行 `signal_xq_waiters_if_any()`（消除每次空 CB `dealloc` 的 `SEQ_CST` `MFENCE`）。
   - 初始化阶段缓存 `g_sel_status`，消除 `enqueue` 路径反复 `sel_registerName("status")`。
4. **`wait_flight_conflicts` 无冲突短路**：
   - 单队列且无 HDR10 写入（`!xq_active && info.raw_sid == 0`）直接跳过冲突等待。
   - `wait_flight_conflicts` 内部在 `g_flight_count <= 1` 时零锁返回；多 flight 场景先在 `g_lock` 下做一次轻量无冲突判定，无冲突直接返回，避免每次提交执行 `2× clock_gettime` + `pthread_mutex_lock/unlock` + `2× SEQ_CST` 修改 `g_xq_waiters`。

## 3. 性能 A/B 实测结果

### 3.1 隔离 P 核热路径 Hook A/B（`bench-cpu-ab.txt`，50 万 / 20 万次）

| 热路径 Hook | `v4.4`（线上） | `v4.5`（候选） | 提速倍率 |
|---|---:|---:|---:|
| `is_xq_live_disabled()`（渲染/Blit/Enqueue 检查） | `407.4–600.6 ns/op` | `3.7–14.4 ns/op` | **28× – 160×** |
| `hook_cb_commit()` 空队列（WindowServer / Private CB） | `204.7–237.8 ns/op` | `2.5–3.2 ns/op` | **74× – 82×** |
| `hook_cb_dealloc()` 空队列（每次 CB 销毁） | `25.7–35.1 ns/op` | `1.2–1.3 ns/op` | **21× – 27×** |
| `wait_flight_conflicts()` 单 flight（单队列帧提交） | `105.2–257.6 ns/op` | `0.3–0.4 ns/op` | **300× – 735×** |
| `wait_flight_conflicts()` 双 flight 无冲突（多队列帧提交） | `108.2–142.8 ns/op` | `15.6–20.8 ns/op` | **5.2× – 9.2×** |

### 3.2 实机 Intel Iris Xe Metal 5 轮交替 A/B（`bench-metal-5trial-summary.txt`）

| 实机 Metal 场景 | `v4.4` 中位 / 最小 (ms) | `v4.5` 中位 / 最小 (ms) | 原生无 Hook 中位 / 最小 (ms) | 结论 |
|---|---:|---:|---:|---|
| `1_setFragTex_private`（100 万次 Private 纹理绑定） | `36.16 / 13.99` | **`9.53 / 8.66`** | `4.76 / 4.38` | 纯 hook 开销下降 **55.5%**（中位快 **3.79×**，最小快 **1.62×**） |
| `2_setFragTex_iosurface_BGRA`（50 万次 BGRA IOSurface 绑定） | `16.41 / 14.74` | **`12.63 / 11.86`** | `2.37 / 2.18` | 快 **1.24× – 1.30×** |
| `3_renderEnc_dealloc_private`（4,000 次编码器+销毁） | `54.67 / 29.95` | **`49.04 / 28.39`** | `54.39 / 29.20` | 贴近原生 Metal（中位快 **1.11×**） |
| `5_commit_dealloc_iosurf_BGRA`（2,000 次 BGRA 帧真实提交） | `152.58 / 140.88` | **`138.26 / 89.28`** | `135.70 / 126.10` | 中位快 **1.10×**，贴近原生 Metal |
| `6_2queue_iosurf_noconflict`（2,000 次双队列无冲突提交） | `114.52 / 94.08` | **`105.34 / 69.74`** | `86.06 / 60.51` | 中位快 **1.09×**，最小快 **1.35×** |

## 4. 正确性与稳定性验证结果

### 4.1 CPU 级 Sanitizer 单元测试（零 GPU 提交）
- `test_v45_cpu_unit_asan`（ASan + UBSan）：**6/6 PASS**（空快路径、512 去重 / 2048 Pending、`g_pending_count`/`g_flight_count` 精确守恒、跨队列真实冲突阻塞与唤醒、Event-Wait 防死锁、8 线程 × 2000 并发重放）。
- `test_v45_cpu_unit_tsan`（TSan 8 线程并发压测）：**6/6 PASS（0 数据竞争）**。
- `test_submission_exceptions_v45_asan`（异常安全回归）：**`checks=59 failures=0`**。

### 4.2 实机 GPU 6 组官方回归（与线上 `libv9mtlinitfix v4.8` 共存）
- `test_hdr10_xq_syphon_v45`：**8/8 PASS**（`F2`–`F7`、`D1`/`D2`、`S1` Syphon 懒加载 hook 命中候选 `v4.5`，`failedCases=0`）。
- `test_audit_fixes`：全部 7/7 `libv9hdr10sync` 相关项（YUV `'420v'/'420f'/'x420'/'xf20'/'2vuy'` 跨队列 + `setVertexTexture`/`setVertexTextures`）**PASS (`fail=0/20 maxBad=0`)**（注：与线上 `v4.4` 一致，仅 2 项旧版 `v9mtlinitfix v4.3` 的 `dSplit=0` 计数断言不同且像素均 `0` 错）。
- `test_mtl_rcs_ccs_sync`：**20/20 PASS**（验证与 `v9mtlinitfix v4.8` 完全兼容）。
- `test_presentation_style`：**PASS**（`NATIVE_DEFERRED_RENDER 40/40`, `NATIVE_DEFERRED_HDR 20/20`, `pixels=4096/4096`）。
- `test_coreanimation`：**PASS**（`frames=24 failed=0 p50=3.715ms max=4.137ms`）。
- `test_gpu_dependencies`：**PASS**（`hdr-inherited-dependency` & `enqueue-reordered`, `pixels=4096/4096`, `failed=0`）。

### 4.3 内核安全计数器与崩溃检查
- 新增 `.gpuRestart`：**0**。
- 全部内核安全计数器均保持 **`0`**：`xe-rec-resets=0`、`xe-gpu-reset-diag-count=0`、`xe-rec-pend-resubmits=0`、`xe-boot-fw-ack-timeouts=0`、`xe-ccs-switch-wait-timeouts=0`、`xe-bcs-switch-wait-timeouts=0`、`xe-bcs-idle-wait-timeouts=0`、`xe-fwack-timeouts=0`、`xe-fw-underflow=0`、`xe-fw-leakdrops=0`、`xe-rcs-el1-seen=0`。
