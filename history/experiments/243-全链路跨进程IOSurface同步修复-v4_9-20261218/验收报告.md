# `libv9hdr10sync.dylib` v4.9 实施与候选验收报告（全链路跨进程 IOSurface 同步修复）

- **日期**：2026-12-18
- **工作目录**：`243-全链路跨进程IOSurface同步修复-v4_9-20261218/`
- **目标问题**：根治 `ngreenV130=1` + `ASUSRcsPriSched` 下 Safari（`com.apple.WebKit.GPU`）及原生 AppKit / SwiftUI / CoreGraphics / `CAMetalLayer` 应用偶发的 1 帧（~25 ms）单瓦片纯黑闪屏（取证源：`录屏2026-12-18 21.54.09.mov` `f=0120`，`x=[231..2777], y=[242..1211]` 单块 WebKit 瓦片纯黑）。
- **变更边界**：纯用户态单库升级（`libv9hdr10sync.dylib` `v4.8 → v4.9`），零内核/EFI 改动、零系统/应用签名改动、无需重启系统；完整保留 `01-当前已验证基线/`（v28）及全部历史归档零改动。

---

## 1. 根因与方案摘要

1. **根因**：`v4.8` 仅拦截了同进程内的 `-[CALayer setContents:]` / `+[CATransaction commit]`；但 Safari 网页瓦片由独立进程 `com.apple.WebKit.GPU` 经 `CGIOSurfaceContextCreate` → `QuartzCore` 队列 `com.apple.coreanimation.CGIOSurfaceContext` 异步提交 Metal RenderPass 后再经 `IOSurfaceCreateMachPort` 传给 `Safari`，原生 AppKit/SwiftUI 通过 `QuartzCore` `CABackingStore`、WebGL/ANGLE 通过 `[cb waitUntilScheduled]`、`CAMetalLayer` 通过 `presentDrawable:` 的 `addScheduledHandler:`，均完全绕过 `CALayer.setContents:`，导致高优 `WindowServer` 抢跑读到未完成的纯黑零缓冲。
2. **v4.9 核心实现**（[v9hdr10sync_v4_9.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/source/v9hdr10sync_v4_9.m)，完整 diff 见 [hdr10-v48-to-v49.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/deploy/hdr10-v48-to-v49.diff)）：
   - **路径 A（`QuartzCore` / `CGIOSurfaceContext` 自动同步）**：Hook `-[MTLIOAccelCommandQueue setLabel:]` 并维护 O(1) 缓存表，识别非合成器进程中 `com.apple.coreanimation.*` 队列上写入 `IOSurface` 的无 hazard 命令缓冲，在 `commit` / `commitAndWaitUntilSubmitted*` 后等待 GPU 完成，覆盖 Safari `WebKit.GPU` 新建/复用/双缓冲瓦片以及原生 `CGIOSurfaceContext` / `CABackingStore` / `CARenderer`；
   - **路径 B（`waitUntilScheduled` 升级）**：Hook `-[MTLIGAccelCommandBuffer waitUntilScheduled]`，仅当当前 CB 仍在 `g_flights` 中存在 `IOSurface` 写入且无 `encodeWaitForEvent`/队列 hazard 时升级为 `waitUntilCompleted`，覆盖 ANGLE WebGL（`eglWaitUntilWorkScheduledANGLE`）与 `presentsWithTransaction=YES`；
   - **路径 C（`CAMetalLayer` 完成时呈现 + 直接 `present` 防护）**：通过 TLS 标记将 `_MTLCommandBuffer` 全部 4 个 `presentDrawable*` 入口内部调用的 `addScheduledHandler:` 重定向至 `addCompletedHandler:`（零 CPU 阻塞、零死锁、100% 兼容 `libv9mtlinitfix` 的 CCS drain 顺序与 120 Hz 节拍）；同时懒加载 Hook `CAMetalDrawable` `-present*`（带 `t_in_completed_present` 与 `IOAccel`/`MTL` 内部队列反死锁守卫）；
   - **路径 D（像素格式扩展与独立热开关）**：补充 `'BGRX'`/`'RGBX'`/`'XR24'`/`'BG10'`/`'b64a'`/`'ARGB'`/`'ABGR'` 追踪，新增独立热开关 `V9CGIOSURF_SYNC_DISABLE`、`V9SCHED_SYNC_DISABLE`、`V9PRESENT_SYNC_DISABLE` 与导出遥测 `v9hdr10sync_get_v49_stats()`，`WindowServer`/`loginwindow` 继续 100% 零开销排除。

---

## 2. 构建产物与二进制体检

| 项目 | 校验结果 |
| :--- | :--- |
| 构建产物 | [libv9hdr10sync.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/build/libv9hdr10sync.dylib)（`88,416` 字节，`-O2 -Wall -Wextra -Werror -fno-objc-arc` 零警告） |
| `v4.9` SHA-256 | `7dd21d9d642e52912122bbe5fc2a85bf85f0ce20ae58264e05714dc8e6f09f2e` |
| `v4.8` 基线 SHA-256 | `2cde84429094a5b7b2710c80fb4e3fdc13377425dfeefc316ed2f3b69676f1c3` |
| `install_name` | `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib` |
| `otool -L` 依赖 | 仅 `Foundation`、`Metal`、`IOSurface`、`CoreFoundation`、`libobjc.A.dylib`、`libSystem.B.dylib`（零 `QuartzCore`、`CoreGraphics`、`OpenGL` 依赖） |
| `codesign --verify --strict` | `valid on disk` / `satisfies its Designated Requirement` |

---

## 3. 离线消毒器与实机隔离 A/B 验收记录

### 3.1 离线单元 / ASan+UBSan / TSan（[test_hdr10_v49_unit.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_hdr10_v49_unit.m)）
- `-O2`：**PASS**（`freelist=64, xq_to=0, ca_to=0, cg_waits=2, cg_skips=1, sched_up=1, sched_skips=1, pres_def=5, pres_dir=1, dr_inst=1`）
- `-fsanitize=address,undefined`：**PASS**（0 越界 / 0 UAF / 0 未提交 CB 块泄漏 / 0 UB）
- `-fsanitize=thread`：**PASS**（4 线程 CA 队列缓存竞态 + 120 轮 XQ + 150 轮 CALayer 唤醒压测，0 数据竞争 / 0 超时）

### 3.2 实机双进程优先级倒置 A/B（[test_xproc_v49_live.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_xproc_v49_live.mm)）
隔离注入 `DYLD_INSERT_LIBRARIES=build/libv9hdr10sync.dylib V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1`，未改动线上系统文件：

| 测试场景 | 线上 `v4.8` 基线 | 候选 `v4.9` 隔离注入 |
| :--- | :---: | :---: |
| Mode A：`CGIOSurfaceContext` 新建 `2560×1024 'BGRA'` 瓦片（Safari `WebKit.GPU`） | `2/30`–`24/25` 整块纯黑 | **`0/30`**（`cg_w` 全命中） |
| Mode B：`CGIOSurfaceContext` 复用瓦片交替重绘（无二次 MachPort） | **`25/30` 脏帧** | **`0/30`** |
| Mode C：Metal `waitUntilScheduled` 跨进程交付（ANGLE WebGL / `presentsWithTransaction`） | **`9/30` 整块纯黑** | **`0/30`**（`sched_u=30`） |
| Mode D：真实 `CAMetalLayer` `presentDrawable:` / `atTime:` / `afterMinimumDuration:`（18 帧） | **`18/18` 提前呈递**（`147.8 ms`） | **`0/18` 提前呈递**（`18/18` 回调正常，`147.1 ms`） |
| Mode E：应用线程直接 `[CAMetalDrawable present]`（15 帧） | **`15/15` 未完成即呈递** | **`0/15`**（`pres_dir=15`） |
| Mode F：真实 `encodeWaitForEvent` 死锁保护（CA 队列 `commit` + `CALayer` + `waitUntilScheduled`） | `0.41 ms` | **`0.23 ms`**（`cg_sk=1, sched_sk=1, calayer_sk=1, to=0`） |
| Mode G：`WindowServer` 排除（`V9HDR10_TEST_COMPOSITOR=1`） | — | **`calayer_inst=0, present_inst=0, drawable_inst=0, waits=0`** |

### 3.3 既有全套回归 & 120 Hz 节拍无退化验证
- **Codex / SkiaGraphite `CALayer` 100 帧实机压测**（`test_xproc_calayer_live`）：**`0/100` 脏帧**（`waits=100, skips=1, timeouts=0`，死锁检查 `0.01 ms`）
- **Cross-queue & Syphon 回归**（`test_hdr10_xq_syphon`）：`F2/F3/F4/F5/F7` 全 **`0/20`**、`D1/D2` `0–1 ms` 零死锁、CoreGL & LegacyGL 均指向候选 v4.9（`coreInV9=1, legInV9=1`；安装至 `/Library/GPUBundles/V9AV1/` 后路径断言自动全绿）
- **HDR10 `'l10r'` 跨队列回归**（`diag_cross_queue_race`）：**`0/30` 帧撕裂**
- **120 Hz `CAMetalLayer` 呈现节拍对照**（`cadence_probe_v3 --seconds 3 --mode 0`）：
  - `v4.8`：`shown=174, dropped=2, cb_errs=0, dt_p50=16.667ms, dt_p95=16.717ms, lag_p95=20.669ms`
  - `v4.9`：**`shown=175, dropped=1, cb_errs=0, dt_p50=16.667ms, dt_p95=16.747ms, lag_p95=12.505ms`**（零退化）
- **GPU 健康度**：压测后 `debug.xepm.rec_801_seen = 0`、`csb_sem_fix_abort = 0`、0 新增 `.gpuRestart`。

---

## 4. 部署、热停用与一键回滚命令

```bash
# 0. 只读预检与离线模拟（已完成通过）
python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/deploy/deploy_hdr10_v49.py simulate
python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/deploy/deploy_hdr10_v49.py preflight

# 1. 原子安装（保留 v4.8 字节级备份于 /Library/Application Support/K3502ZA-HDR10-v49-20261218/）
sudo python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/deploy/deploy_hdr10_v49.py apply

# 2. 独立热停用开关（无需重启系统，约 2.15 秒生效）
touch /tmp/v9cgiosurf-sync-disable   # 仅停用 CGIOSurfaceContext / QuartzCore 同步
touch /tmp/v9sched-sync-disable      # 仅停用 waitUntilScheduled 升级
touch /tmp/v9present-sync-disable    # 仅停用 CAMetalLayer presentDrawable 同步

# 3. 一键原子回滚回 v4.8（字节级还原）
sudo python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/243-全链路跨进程IOSurface同步修复-v4_9-20261218/deploy/deploy_hdr10_v49.py rollback
```

---

## 5. 上线后无注入自然加载实测验收（2026-12-18 22:47–22:52）

所有验收均在**无 `DYLD_INSERT_LIBRARIES`、无测试覆盖环境变量**的真实线上加载链路（`libv9av1_autoload.dylib` 自然加载）下执行：

- **线上产物校验**：
  - `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib`：`88,416` 字节，权限 `-rwxr-xr-x root:wheel`，SHA-256 `7dd21d9d642e52912122bbe5fc2a85bf85f0ce20ae58264e05714dc8e6f09f2e`（精确匹配候选 `v4.9`）。
  - `codesign --verify --strict --verbose=2`：`valid on disk` / `satisfies its Designated Requirement`。
- **`test_xproc_v49_live --expect-clean`（自然加载）**：**`ALL_V49_LIVE_CHECKS_PASS`**（`has_v49_sym=1`）
  - Mode A（`CGIOSurfaceContext` 新建 `2560×1024 'BGRA'`）：`bad=0/30, full_black=0/30, avg_flush=3.00ms`
  - Mode B（`CGIOSurfaceContext` 复用瓦片）：`bad=0/30`
  - Mode C（`waitUntilScheduled` 交付）：`bad=0/30, full_black=0/30`
  - Mode D（真实 `CAMetalLayer` `presentDrawable*` 18 帧）：`premature=0/18, presentScheduled_fired=18/18, total=149.1ms`
  - Mode E（直接 `[CAMetalDrawable present]`）：`premature=0/15`
  - Mode F（真实 `encodeWaitForEvent` 死锁检查）：`0.44 ms`（`<50 ms`）
  - 遥测：`calayer(inst=1 w=0 sk=1 to=0) v49(cg_w=60 cg_sk=1 sched_u=30 sched_sk=1 pres_def=18 pres_dir=15 pres_inst=1 dr_inst=1)`
- **既有回归全套（自然加载）**：
  - `test_xproc_calayer_live`：**`LIVE_XPROC_CALAYER_ALL_PASS`**（Mode 0–3 共 `0/100` 撕裂，死锁 `0.01 ms`）
  - `test_hdr10_xq_syphon`：**`SUMMARY: failedCases=0`**（**8/8 全绿**，`F2/F3/F4/F5/F7` 全 `0/20`，`D1/D2` `1 ms`，`S1_Syphon_LazyLoad_HookCheck PASS` 命中 `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib`）
  - `diag_cross_queue_race`：**`0/30` 帧撕裂**
  - `cadence_probe_v3 --seconds 3 --mode 0`：`shown=172, unsubmitted_or_dropped=1, cb_errs=0, dt_p50_ms=16.666, dt_p95_ms=16.754, drwait_p95_ms=0.127`
- **GPU 健康度 & 统一日志**：
  - `debug.xepm.rec_801_seen = 0`、`debug.xepm.csb_sem_fix_abort = 0`、`0` 新增 `.gpuRestart`。
  - 统一日志（`org.local.asus.v9hdr10sync`）确认 `cgiosurf_sync`、`sched_upgrade`、`present_deferred`、`drawable_present_sync`、`calayer_sync`、`Syphon glFinish sync` 与跨队列 `commit` 同步全部自然触发。
- **进程生效提醒**：验收时检测到当前 `Safari`（PID `5447`）及其 `com.apple.WebKit.GPU`（PID `5456`）仍启动于 `21:08`（部署前，内存中映射旧版 `v4.8` inode），需完全退出（`⌘Q`）并重开 Safari 及其他部署前已打开的应用以切换至 `v4.9`。
