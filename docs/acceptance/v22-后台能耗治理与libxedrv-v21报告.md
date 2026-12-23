# 后台能耗治理与 `libxedrv.dylib` (`v21-hotpath-cache`) 热路径优化报告

- **时间**：2026-12-11 19:13 (+08:00)
- **工作目录**：`07-增量诊断/20261211-1901-后台能耗治理与libxedrv热路径优化/`
- **当前状态**：
  - **第 1 项（后台能耗治理）**：**已生效并完成 9 分钟持续复检**。
  - **第 2 项（`libxedrv.dylib` `v21-hotpath-cache`）**：**已完成构建、严格签名、CPU+实机 Metal A/B 压测与 5 组官方 GPU 回归验证，尚未替换线上 `/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle`。**

---

## 一、第 1 项：后台能耗治理实测（已生效）

| 优化项 | 优化前实测 | 优化后实测 | 备份与回退 |
|---|---|---|---|
| `IPMenuBar` (`local.user.ipmenubar`) | `refreshIntervalSeconds = 3.0`，持续 **`10.4%–27.8% CPU`**（8 分钟累计 `34.79s`），连带 `trustd` `2.2%`、`mDNSResponder` `0.5%` | `refreshIntervalSeconds = 60.0`（保留 `IPMenuBarWatcher` 切网实时刷新），实测 **`0.0% CPU`**（9 分钟累计仅 `3.79s`，降载 **~10×**），`trustd`/`mDNSResponder` 降至 `0.0%` | `backup/local.user.ipmenubar.before.plist` |
| 过期 12-09 唤醒诊断采集器 (`local.asus.k3502za-wake-source-capture`) | 常驻 Python 3.9 每 2s 轮询 IORegistry，已累积 161 份快照（232 MB） | 已 `launchctl bootout` 卸载并移出 LaunchAgents（原始快照目录未删除） | `backup/local.asus.k3502za-wake-source-capture.plist` |
| 整机空闲态 | `kernel_task` `9.7%`、`WindowServer` `3.5%` | `kernel_task` `1.9%`、`WindowServer` `0.6%–1.9%` | — |

> **Spotlight 隐私建议**：如需消除开机 `mds_stores`（72% CPU / 3.54 GB 读盘）对 17 GB 归档目录的索引开销，建议在「系统设置 → Siri 与聚焦 → 聚焦隐私」中添加 `~/Documents/ASUS-K3502ZA-完整基线与记录-20261122`（不向归档内写入任何文件，100% 保留原有目录与 SHA-256 哈希）。

---

## 二、第 2 项：`libxedrv.dylib` (`v21-hotpath-cache`) 热路径优化与验收

- **基线来源**：与线上 `/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib`（SHA-256 `9a56b0557c92fdd3689e0aabdaee9139a74e175d18a34c8455b485fb2ca9a17c`）完全一致的 `libxedrv-candidate.m` + `asus-gva-control.h`。
- **候选产物**：
  - `source/libxedrv_v21.m`（SHA-256 `261bd7b8f985960458de753b94b5495facfb5a30519b72b538c380af509bcc7d`）
  - `libxedrv.dylib`（SHA-256 `440c49870cdac94fcf0accd407b43a3a487b28967a933041359dc3073556b130`，`-Wall -Werror` 零警告，`codesign --verify --strict` 通过，依赖列表与原版 100% 一致、零 OpenGL/QuartzCore 依赖）。
  - `asus_install_gva_policy()` 与 `asus_gva_control.h` **一字未改**。

### 2.1 零语义变更热路径优化摘要（见 `v20-to-v21.diff`）
1. **`from_driver()` 去除 `dladdr()` 全局锁**：初始化解析一次 `AppleIntelTGLGraphicsMTLDriver` 的 Mach-O `__TEXT` 地址区间 `[g_drv_text_lo, g_drv_text_hi)`（实机已确认 `textBounds=1`），热路径退化为 2 条指令区间比较，失败自动回退 `dladdr()`。
2. **`sem_compressao_owned()` 零拷贝与即时释放**：缓存 `MTLTextureDescriptorInternal` 类与 selector；当 `allowGPUOptimizedContents == NO` 时零拷贝直接返回；需拷贝时在驱动调用后立即 `[dd release]`，消除 autoreleasepool 堆积。
3. **常规成功统计日志门控至 `XE_LOG=1` + 线程安全日志锁**：
   - `tex_stat()`、`rp_log()`、`rhm_wrapper()`（消除每次编译器回收最多 128 次 `mach_vm_read_overwrite` 系统调用）及 `NOCOPY`/`MIP`/`FILL`/`COPIA`/`STENCIL64K ok` 默认不刷盘、不发 `syslog(LOG_ERR)`；
   - **100% 无条件保留**：所有 `NIL`/`FALHOU`/失败日志、`CRASH` 崩溃栈、`ASUS-GVA v3` 策略日志及 `WindowServer` 启动确认行。
4. **缓存所有热路径 `getenv()` / `SEL` / `Class` + `os_unfair_lock`**：消除 `xe_tex_largo` 每次 IOSurface 建纹理调用 `getenv("XE_NOWIDEPITCH")`；`xe_realinha64k` 优先判断 `pixelFormat` 跳过 99.9% 非 Stencil 纹理的 `storageMode`/`usage` 消息发送；`xe_pattern(pat4=0)` 直查关联对象避免 `NSMutableDictionary`/`@(0)` 装箱。

### 2.2 性能 A/B 实测结果

#### 隔离 CPU 热路径 A/B（`bench-xedrv-cpu-ab.txt` / `bench-cpu-full-*.txt`）

| 热路径 | `v20`（线上） | `v21`（候选） | 提速倍率 |
|---|---:|---:|---:|
| `from_driver()`（管线描述符 `pd_wrapper`/`att_wrapper`） | `587.4–811.9 ns/op` | **`1.6–8.7 ns/op`** | **68× – 480×** |
| `w_tex_dev`（`allowGPUOptimizedContents=NO`） | `95.4–115.8 ns/op` | **`15.5–33.5 ns/op`** | **3.0× – 7.5×** |
| `w_tex_dev`（`allowGPUOptimizedContents=YES`） | `81.1–103.3 ns/op` | **`61.3–62.0 ns/op`** | **1.32× – 1.68×**（零 autorelease 堆积） |
| `xe_tex_largo` 快拒（1920×1080 BGRA IOSurface） | `58.5 ns/op` | **`3.1 ns/op`** | **18.6×** |
| `rp_log` 成功路径 | `6.1–8.7 ns/op` | **`0.6–1.2 ns/op`** | **5.2× – 14.5×** |

#### 实机 Intel Iris Xe Metal A/B（`bench-metal-ab.txt` + 终版确认，通过 `DYLD_LIBRARY_PATH` 隔离加载候选库）

| 实机 Metal 场景 | `v20`（线上） | `v21`（候选） | 结论 |
|---|---:|---:|---|
| `3_real_newRenderPipeline`（400 次真实渲染管线构建） | `25.51 ms` 中位 / `15.29 ms` 最小 | **`4.37 ms` 中位 / `4.35 ms` 最小**（终版 `5.21 ms`） | **3.5× – 5.8× 提速** |
| `1_real_newTex_priv_optNO`（4,000 次 Private 纹理） | `41.72 / 33.38 ms` | 终版 **`27.93 ms`**（`6.98 us/op`） | 快 **1.20×–1.49×** |
| `2_real_newTex_iosurf_BGRA`（4,000 次 BGRA IOSurface 纹理） | `26.58 / 21.31 ms` | 终版 **`20.35 ms`**（`5.09 us/op`） | 快 **1.05×–1.31×** |
| 非 `XE_LOG` 下的 `/tmp/xedrv-*.log` 写入 | 每进程写盘 + `syslog(LOG_ERR)` | **`False`（零文件创建、零日志刷盘）** | 彻底静音 |

### 2.3 正确性与全栈兼容验收（与线上 `libv9mtlinitfix v4.8` + `libv9hdr10sync v4.5` 三库共存）
- **CPU ASan + UBSan**：`UNIT_AND_BENCH_OK`（0 错误、0 泄漏）。
- **实机不变量自检**：`CHECK_STENCIL64K PASS (8/8 aligned)`、`CHECK_FILL_AND_ALIGNED_B2B PASS`、`XE_LOG=1` 实证 `textBounds=1`。
- **5 组官方 GPU 回归全通**（`xedrv-regression-summary.json`）：
  - `test_hdr10_xq_syphon`（`failedCases=0`）、`test_mtl_rcs_ccs_sync`（`0/20`）、`test_presentation_style`（`failed=0`）、`test_coreanimation`（`24/24`，`p50=3.611 ms / max=4.265 ms`）、`test_gpu_dependencies`（`failed=0`）。
- **内核安全状态**：全部 11 项安全计数器保持 **`0`**，`0` 新增 `.gpuRestart`。
