# `libv9hdr10sync.dylib` v4.8 实施与验收报告（CALayer 跨进程 IOSurface 同步修复）

- **日期**：2026-12-18
- **工作目录**：`242-CALayer跨进程IOSurface同步修复-v4_8-20261218/`
- **目标问题**：修复 Codex（Chromium 159 `SkiaGraphite` / Dawn Metal）及同类 Metal + `CALayer` 应用在 `ngreenV130=1` + `ASUSRcsPriSched` 优先级调度下偶发跨进程窗口闪烁（整窗白闪 / 透明穿透 / 陈旧复用帧 / 局部脏矩形斜切）。
- **变更边界**：纯用户态单库升级（`libv9hdr10sync.dylib` `v4.7 → v4.8`），零内核/EFI 改动、零 `/Applications/Codex.app` 改动与签名改动、无需重启系统；完整保留 `01-当前已验证基线/`（v27）与全部历史归档零改动。

---

## 1. 根因与方案摘要

1. **根因**：`ngreenV130=1` 下 `Gen11::barrierSubmission()` 为空操作且 `ASUSRcsPriSched` 赋予 `WindowServer` 8:1 高优先级配额；Chromium 159 `SkiaGraphite` 提交 `'BGRA'` `IOSurface` 写入后立即通过 `-[CALayer setContents:]` + `+[CATransaction commit]` 交由 `WindowServer` 合成，未等待 GPU 写入完成；`v4.7` 仅保护 HDR10 跨进程与同进程跨队列，未拦截 `CALayer` 跨进程交付边界。
2. **v4.8 核心实现**（[v9hdr10sync_v4_8.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/source/v9hdr10sync_v4_8.m)，完整 diff 见 [hdr10-v47-to-v48.diff](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/deploy/hdr10-v47-to-v48.diff)）：
   - 运行时动态 Hook `CALayer`（`-setContents:`、`-setContentsChanged`）与 `CATransaction`（`+begin`、`+commit`、`+flush`），**零 `QuartzCore`/`OpenGL` 链接依赖**；
   - 显式 `[CATransaction begin]...[CATransaction commit]` 内将涉及的 `IOSurfaceID` 记入线程局部缓冲（`CALAYER_TX_MAX_SIDS=32` + 溢出保守回退），延迟至最外层 `+commit`/`+flush` 统一等待，使 GPU 渲染与 CPU 图层树更新并行；非显式事务则在 `-setContents:`/`-setContentsChanged` 即时等待；
   - 仅当目标 `IOSurfaceID` 仍存在于未完成且无 hazard 的 `g_flights` 写入表时才等待（`g_flight_count == 0` 单次原子加载零锁退出，单次上限 `300 ms`）；遇到 `encodeWaitForEvent` / 同队列 hazard 立即放行杜绝死锁；
   - `WindowServer` / `loginwindow`（`g_is_system_compositor != 0`）完全跳过安装与执行；
   - 补充 `'RGBA'` FourCC 跟踪，并将 XQ 与 CALayer 开关正交解耦，新增热停用开关 `V9CALAYER_SYNC_DISABLE=1`、`/tmp/v9calayer-sync-disable`、`/Library/GPUBundles/v9calayer-sync-disable`（约 2.15 秒无锁生效）；
   - 新增遥测导出符号 `v9hdr10sync_get_calayer_stats()`，100% 保留 v4.7 既有 HDR10、Telegram GL、OBS Syphon、XQ 跨队列与全部导出接口。

---

## 2. 构建产物与二进制体检

| 项目 | 校验结果 |
| :--- | :--- |
| 构建产物 | [libv9hdr10sync.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/build/libv9hdr10sync.dylib)（`76,752` 字节，`-O2 -Wall -Wextra -Werror -fno-objc-arc` 零警告） |
| `v4.8` SHA-256 | `2cde84429094a5b7b2710c80fb4e3fdc13377425dfeefc316ed2f3b69676f1c3` |
| `v4.7` 备份 SHA-256 | `7a406bb27d0feb26a6dfdb742007fcf54ba451879270ad01fd412bfd18af4278`（备份位置：`/Library/Application Support/K3502ZA-HDR10-v48-20261218/libv9hdr10sync.dylib`） |
| `install_name` | `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib` |
| `otool -L` 依赖 | 仅 `Foundation`、`Metal`、`IOSurface`、`libSystem.B.dylib`、`CoreFoundation`、`libobjc.A.dylib`（零 `QuartzCore`、零 `OpenGL`） |
| `codesign --verify --strict` | `valid on disk` / `satisfies its Designated Requirement`（Ad-hoc 签名与 v4.7 一致） |
| 线上安装状态 | 已通过 [deploy_hdr10_v48.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/deploy/deploy_hdr10_v48.py) 原子切换至 `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib`（`root:wheel 0755`） |

---

## 3. 测试与真机验收记录

### 3.1 离线单元 / 消毒器 / 并发压测（[test_hdr10_v48_unit.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/tests/test_hdr10_v48_unit.m)）
- `-O2`：**PASS**（`freelist=64, xq_timeouts=0, calayer_installed=1, calayer_waits=71, calayer_skips=2, calayer_timeouts=0`）
- `-fsanitize=address,undefined`：**PASS**（0 内存越界 / 0 泄漏 / 0 UB）
- `-fsanitize=thread`：**PASS**（120 轮 XQ + 200 轮 CALayer 多线程唤醒压测，0 数据竞争 / 0 丢失唤醒 / 0 超时）

### 3.2 真机双进程 GPU 优先级倒置 `CALayer` 竞态 A/B 验收（[test_xproc_calayer_live.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/tests/test_xproc_calayer_live.mm)）
Writer 设 `setGPUPriority(4)`（低优先级，模拟应用 Tier 2/3）+ 预载满负载渲染缓冲，Reader 设 `setGPUPriority(1)`（高优先级，模拟 `WindowServer` Tier 0/1）：

| 测试场景 | 基线未保护（`V9CALAYER_SYNC_DISABLE=1`，等效 v4.7） | 安装后纯自然加载 `v4.8`（无 `DYLD_INSERT_LIBRARIES`） |
| :--- | :---: | :---: |
| Mode 0：`BGRA` 2880×1500 sRGB `TextureView` + `encodeSignalEvent` + `CATransaction` | `0/40`（`waits=0`） | **`0/40`**（`waits` 全部命中，`encodeSignalEvent` 零误跳过） |
| Mode 1：`RGBA` 1920×1080 Compute `ShaderWrite` + `CATransaction` | `0/20` | **`0/20`** |
| Mode 2：`RGhA` 1920×1080 Blit + `setContentsChanged` + `CATransaction` | **`4/20` 全帧陈旧脏帧** | **`0/20`** |
| Mode 3：`BGRA` 2880×1500 隐式 `setContents:` | **`3/20` 全帧陈旧脏帧** | **`0/20`** |
| 合计竞态脏帧 | **`7/100`** | **`0/100`**（`waits=100, timeouts=0`） |
| 死锁保护（未触发 `encodeWaitForEvent`） | `0.01 ms` | **`0.01 ms`**（`skips_delta=1, timeouts=0`） |
| `WindowServer` 排除（`V9HDR10_TEST_COMPOSITOR=1`） | — | **`installed=0, waits=0, skips=0, timeouts=0`** |

### 3.3 既有全套回归（安装后纯自然加载，无任何环境变量）
- `test_hdr10_xq_syphon`：**8/8 PASS**（`F2/F3/F4/F5/F7` 全 `0/20`、`D1/D2` `1ms` 零死锁、`S1_Syphon_LazyLoad_HookCheck PASS`，CoreGL/LegacyGL 均指向 `/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib`）
- `diag_cross_queue_race`（HDR10 `'l10r'`）：**`0/30` 帧撕裂**
- 统一日志核验（`subsystem == "org.local.asus.v9hdr10sync"`）：确认自然加载输出 `v9hdr10sync v4.8[...] calayer_sync via=CATransaction.commit waits=1 ...`、`installed Syphon glFinish sync` 与 HDR10 `raw_waits=1`
- GPU 健康度：`recoveryCount=0`，测试后 `Device Utilization %=0`

### 3.4 Codex 实机交互验收
- **结论：已通过**（2026-12-18 20:27 用户实机复测确认 Codex 窗口闪烁消失、交互正常，批准与 `NootedGreenK3502ZAV27Perf1.kext` 一并封版进入 **v28**）。

---

## 4. 热停用与一键回滚命令

```bash
# 临时热停用 CALayer 同步（约 2.15 秒生效，无需重启应用/系统）
touch /tmp/v9calayer-sync-disable
rm -f /tmp/v9calayer-sync-disable   # 恢复启用

# 一键原子回滚回 v4.7（字节级还原）
sudo python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/deploy/deploy_hdr10_v48.py rollback
```
