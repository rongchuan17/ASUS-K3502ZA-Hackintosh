# 《K3502ZA 驱动与 macOS 搭配深度审计报告》

- **审计时间**：2026-12-07（归档整理：2026-12-09 22:12，Asia/Shanghai）
- **审计对象**：ASUS VivoBook K3502ZA（`i5-12500H` / ADL-P `8086:46A6` 伪装 TGL `0x9a49`，BIOS 312，40 GB RAM，12 核关闭超线程，2880×1620 @ 120 Hz OLED，macOS Tahoe `26.7.1` Build `25G241`）
- **审计时线上运行态**：
  - 内核驱动：`NootedGreenK3502ZASingleELV9p.kext 1.0.0`（UUID `3A1B6803...`，`xe-v9p-n=10`，`psmi=0x1090`）、`K3502ZAPS2Guard.kext 1.1.0`（`274429FF...`）、`K3502ZALVPass.kext 1.0.2`（`01D9B3ED...`）、`S0ixStandbyK3502ZAPowerButtonV4.kext 0.5.10`、`ForbiddenItlwm.kext 0.7.0-beta.1`（`itlwm_lqmint=15`）、`BTLEAdvFixup.kext 0.9.9`
  - 用户态组件：`/Library/GPUBundles/V9AV1/`（审计时线上为热更 `libv9mtlinitfix.dylib v4.1`、`libv9hdr10sync.dylib v4`、`autoload v5`、`hevcenc v3`、`h264enc`）、`libxedrv.dylib`、`/System/Library/Caches/xe.bundle`
- **只读与零故障合规声明**：
  1. 审计全程严格只读，未修改 `/Library/GPUBundles/`、EFI、`01-当前已验证基线/` 或任何系统与工作区文件；所有临时探测程序及衍生 `/tmp/xedrv-*.log` 已彻底清理。
  2. 每次 GPU / 编解码压测前后均采集 `ioreg -rn IntelAccelerator`、`sysctl debug.xepm` 与 `/Library/Logs/DiagnosticReports/`：**全程 `recoveryCount = 0 -> 0`，历史 `.gpuRestart` 总数恒为 `73`，零新增 `.gpuRestart`、零新增 `.ips`、零显存/`IOSurface` 泄漏**。

---

## 〇、`2026-12-07 15:18`「鼠标能动、大小写有反应、无法打字」卡死现场取证

### 结论：绝非 PS/2 键盘失灵，而是 `BCS0` (`stampIdx=32/33`) 孤儿 Stamp 触发 `GPURestartSkipped` 永久死锁

统一日志精确时间线：

```text
15:18:04.135 -> 15:18:08.135 kernel (IOAcceleratorFamily2):
  IOAccelEventMachine2::waitForStamp: timeout waiting for IntelAccelerator stamp 90739 (gpu_stamp=90738)
  GPURestartSignaled stampIdx=32 type=4 -> setting restart type to 4 (channel 32) -> GPURestartDequeued
15:18:10.622 / 15:18:10.916 WindowServer[216:1d740] [EventProcessing]:
  Set capslock state: 1 -> didUpdateCapsLockLEDState:1 ; Set capslock state: 0 -> didUpdateCapsLockLEDState:0
15:18:11.332 kernel: restart_channel(): GPURestartSkipped stampIdx=32 type=4 (no channel associated with stamp_idx 32)
15:18:12.333 -> 15:18:15.528 kernel: checkGPUProgress() stampIdx=32,33 type=2 -> GPURestartSkipped stampIdx=32 type=2 ...
```

1. **为何鼠标能动、大小写灯正常**：`VoodooPS2Keyboard` + `K3502ZAPS2Guard 1.1.0` + `WindowServer` `EventProcessing` 线程全部存活，硬件光标直写 Display Plane 寄存器，不经 3D/Blit 队列。
2. **为何无法打字且没有新增 `.gpuRestart`**：`stampIdx=32/33` 属于 `BCS0`（Blitter，`Engine 2`，通道 `32..35`），进度差 1 个序号（等待 `90739`，硬件停在 `90738`）。由于 `BCS0` 硬件环已回到 Idle（`0x22234=0x00088001`）且驱动 `getActiveContexts(2)` 为空，`restart_channel()` 每次耗时 ~3.2s 后均跳过复位（`GPURestartSkipped`），导致前台焦点窗口永久卡死在 `XE-PAGESYNC`（`waitForStamp(90739)`）。
3. **直接诱因（热更双版本混跑）**：`11:56` 开机时加载的是无熔断/无系统进程豁免的旧 `v4.0`；`14:06` 热装 `v4.1` 后未重启，`Antigravity Helper (GPU)`、`WallpaperAerialsExtension` 等长驻进程继续运行已 unlink 的 `v4.0` inode 持续冲击 `BCS0`，先后在 `14:51:09` 触发 `Signature: 2800`、在 `15:18:04` 触发孤儿 Stamp 永久死锁。
4. **全新重启 + 两轮真实 S0ix 睡醒后核验**：全部系统关键进程（`WindowServer`、`loginwindow`、`SecurityAgent`、`Dock`、`ControlCenter`、`Wallpaper*`）均已加载最新 `v4.1`/`v4` 且正确豁免；`K3502ZAPS2Guard 1.1.0` 两轮真实睡醒自检 `wake_verifies=2`、`last_cmdbyte=0x65`、`last_wake_ack=1`，`recoveryCount=0`。

---

## 一、P0 高危隐患（可能导致整机卡死 / 进程闪退 / OTA 或清缓存后黑屏）

### [P0-1] 【已实测复现】`BCS0` (`stampIdx=32..35`) Idle Messaging 吞单与孤儿 Stamp 永久死锁
- **确凿证据**：
  1. `15:18:04` 死锁统一日志（见第〇节）。
  2. `/Library/Logs/DiagnosticReports/Kernel_2026-12-07-145109_123456deMacBook-Pro.gpuRestart`（L743–L761）寄存器转储：`RCS0` `[0x2050] = 0x00001090`（`v9p` 已加 `RING_PSMI_CTL` 保护），但 **`BCS0` `[0x22050] = 0x00000010`（未保护）**、`[0x22054] = 0x0000000a`（10 时钟超短滞回）、`[0x22234] = 0x00088001`（Idle），同时 **`[0x22510:0x22514] = 0x415b4319:0x600000c0`（Context ID 6 已写入 `BCS_ELSQ[0]` 却未被锁存）**。
  3. 内核源码 `07-增量诊断/20261202-1908-NootedGreen-v9p-ADLP-RCS全EU挂死修复/v9p-graphics/source/kern_gen11.cpp`（L11650–L11715）仅在 `FORCEWAKE_RENDER_GEN9` 下对 `0x2050` 写入 `(0x1080u<<16)|0x1080u`（bit 12 + bit 7），未保护 `0x22050`；且 `xePrepSubmit`（L3143–L3175）在 `IDLW` 自旋刚等到 `(st & 0xff) == 0x01` 的 0 µs 边沿因 `else if (dly)` 跳过了 `50 µs` 稳定延时。
  4. `ASUSUiTimeoutDiag.hpp`（L47–L51, L123–L142）孤儿 Stamp 兜底仅覆盖 `24..31`（`CCS0`），且 `OrphanSlot slots[8]` 定长（`static_assert(sizeof(OrphanState)==232)`），对 `BCS0` `32..35` 完全无自愈能力。
- **触发条件**：`BCS0` 退出活跃 Context 转入 Idle Messaging 的微秒级边沿收到新 `ELSQ` 提交，锁存脉冲丢失留下孤儿 Stamp。
- **最小副作用修复建议**：
  1. 在 `NootedGreen` 新分支中，在持有 **`FORCEWAKE_BLITTER_GEN9`** 时向 `0x22050` 写入 `(0x1080u << 16) | 0x1080u`（bit 12 + bit 7），并在 `xePrepSubmit` 当 `us > 0 && dly > 0` 时补足 `IODelay((unsigned)dly)` 避开翻转边沿；
  2. 将 `OrphanSlot slots[8]` **扩容为 `slots[12]`**（更新 `static_assert` 为 `328` 字节，防止越界写 Panic），并将 `evaluateCcsOrphan` 扩展支持 `r.index` `32..35`（`engine == 2`）孤儿 Stamp 自动推进兜底。

### [P0-2] 【静态发现 + 实机确认】`/System/Library/Caches/xe.bundle`（~75 MB Metal 编译器栈）完全游离于基线、体检、OTA 复原与 LVPass 白名单之外
- **确凿证据**：
  1. `/System/Library/Caches/xe.bundle/Contents/MacOS/` 存放 `libMTLIGCCompilerPlugin*.dylib`、`libLLVMbridge.dylib`、`libIGIL-Metal.dylib`、`libigc*.dylib` 等 7 个 Metal Shader 编译器核心库；在 `01-当前已验证基线/系统安装文件`、`20261206-1818` 版 `k3502za_health_check.sh` 与 `k3502za_ota_restore.sh` 中**全部缺失**。
  2. `07-增量诊断/20261130-1330-定向放行LibraryValidation恢复原生TCC-K3502ZALVPass/src/kern_start.cpp`（L56–L67）白名单仅放行 `/Library/GPUBundles/` 等路径，未包含 `xe.bundle`（当前仅靠 SIP 关闭豁免加载）。
- **触发条件**：执行系统缓存清理工具清空 `/System/Library/Caches/*`、macOS OTA 更新重置缓存，或未来收紧 SIP，将导致 `MTLCompilerService` 失效、`WindowServer` 黑屏且 `ota_restore.sh` 无法自救。
- **最小副作用修复建议**：将 `xe.bundle` 完整归档入灾备目录/下一版基线并纳入 `health_check.sh` 与 `ota_restore.sh` 校验/恢复；在 `K3502ZALVPass` 白名单补充 `/System/Library/Caches/xe.bundle/` 与 `/System/Volumes/Data/System/Library/Caches/xe.bundle/`。

### [P0-3] 【已实测证明】`libv9mtlinitfix.dylib v4.1` `managed_writes` 缓存未 `CFRetain` 裸指针（Use-After-Free）
- **确凿证据**：`07-增量诊断/20261207-0035-Metal全局RCS-CCS跨引擎同步修复/v9mtlinitfix_v4_1.m`（L675–L677, L913）将 `MTLTexture` 以裸 `void *` 存入 `slot->managed_writes[]`，实机探针在 `commandBufferWithUnretainedReferences` 上测得槽位驻留期间 `CFGetRetainCount(mtex) == 1`。
- **触发条件**：使用 `commandBufferWithUnretainedReferences` 或在局部 `@autoreleasepool` 中创建短命纹理/TextureView 并在 `[renderEnc endEncoding]` 后立即释放，随后同 CB 切 `computeCommandEncoder` 时，对悬垂指针发 `synchronizeResource:` 直接触发 `EXC_BAD_ACCESS`。
- **最小副作用修复建议**：入表时 `CFRetain`；在 `take_cb_snapshot`、`get_cb_snapshot`、`clear_cb_rcs_writes_only`、`hook_cb_dealloc` 与 LRU 驱逐四处先锁内摘出指针、再在 `g_eng_lock` 锁外 `CFRelease`。

---

## 二、P1 中危隐患（特定应用花屏 / 3D 阴影异常 / 后台唤醒 / OTA 降级）

### [P1-1] 【已实测复现：`63.3%–79.3%` 读脏】`v9mtlinitfix v4.1` 将默认无 `IOSurface` 的 `Managed` 纹理误导入空操作快路径
- **确凿证据**：x86_64 macOS 默认 `MTLTextureDescriptor` 为无 `IOSurface` 的 `MTLStorageModeManaged`。`v9mtlinitfix_v4_1.m`（L668–L683）仅凭 `sm == MTLStorageModeManaged` 即跳过 `syncTex` 改走 `[blit synchronizeResource:mtex]`，但 Intel UMA 驱动对非 `IOSurface` 纹理该调用**不发射 `BCS0` 硬件命令**。实机对照：
  - 默认 `Managed (无 IOSurface)`：`SameCB` 短测 `19/30`（**`63.3%`**）读脏；30s 稳态压测 **`1,045/1,318`（`79.3%`）读脏**；
  - `Managed + IOSurface`：`0/30`（`0.0%`）；`Private`（走 `syncTex`）：`0/30`（`0.0%`）。
- **触发条件**：任意 Metal 应用使用默认 `MTLTextureDescriptor` 离屏渲染后，在同一 `MTLCommandBuffer` 内切 Compute 读取该纹理或同 Pass 写出的 Buffer。
- **最小副作用修复建议**：L669 改为 `if (sm == MTLStorageModeManaged && [(id<MTLTexture>)wtex iosurface] != NULL)`，非 `IOSurface` 的 `Managed` 纹理统一走 `has_private_write = 1`（`syncTex`）。

### [P1-2] 【已实测复现：`56.25%` 读脏】`v9mtlinitfix v4.1` `clear_cb_rcs_writes_only` 误清 `s->engine` 击穿 `SplitCB` 同步
- **确凿证据**：`v9mtlinitfix_v4_1.m`（L623–L637）在 `encodeSignalEvent:` 与 `presentDrawable*` 路径中将 `s->engine` 清为 `ENGINE_NONE`，导致 `hook_cb_commit`（L1303/L1320）跳过 `wait_queue_inflight` 与 `reserve_q_inflight`；同时 `!snap.has_ev_wait && wake != 0` 使带 `encodeWaitForEvent:` 或 `commitAndHold` 的 CB 漏记在途。实测同队列 `CB1(RCS0) -> CB2(CCS0 + encodeSignalEvent:)` 爆发 **`9/16`（`56.25%`）读脏**（无 `encodeSignalEvent:` 对照组为 `0/16`）。
- **触发条件**：Dawn/WebGPU/游戏引擎在 `SplitCB` 末尾调用 `encodeSignalEvent:` 或 Compute 直出调用 `presentDrawable:`。
- **最小副作用修复建议**：删除 L629 `s->engine = ENGINE_NONE;`；L1303 改为 `if ((snap.needs_split_wait || snap.engine != ENGINE_NONE) && !sync_off)`；`has_ev_wait` 仅跳过当前 `commit` 前等待而不跳过 `reserve_q_inflight`。

### [P1-3] 【已实测复现 + 反汇编定案】内核 `XE-NODEPTH` 与 `MTLDriver` Depth Hi-Z 冲突，所有渲染 Depth 纹理采样/回读恒为 `0.0000`
- **确凿证据**：实测 `Depth32Float` 3D 深度测试（Z-Test）100% 正常（`ZTestRGB=(0,255,0)`），但 Fragment `sample`/`read`、Compute `read` 与 Blit 回读全为 `0.0000`（期望 `0.6250`；无 Hi-Z 的 `Stencil8` 回读 `0x5A` 正常），且关闭全部 V9 Hook 后依然如此。根因系内核 `kern_gen11.cpp`（L5888–L5895）`XE-NODEPTH` 为防 Tahoe `resolve_hiz_g7` Panic 将 `IntelAccelerator::submitDepthResolve` 桩化为 `return 0`，而用户态 `MTLDriver` 仍按 `m_Info+0x13c != 0` 开启了 `3DSTATE_DEPTH_BUFFER` DW1 bit 22 Hi-Z。
- **触发条件**：3D 游戏/渲染引擎将 Depth 纹理用作 Shadow Map、SSAO、景深或延迟渲染深度采样。
- **最小副作用修复建议**：在 `MTLDriver` 纹理初始化 Hi-Z 分配点对含 `MTLTextureUsageShaderRead` 的 Depth 纹理令 `m_Info+0x13c = 0`（纯遮挡 Depth 保留 Hi-Z 加速）。

### [P1-4] 【已实测复现】`libv9hdr10sync.dylib v4` 跨队列 `IOSurface` 漏掉多平面 YUV 与 `setVertexTexture:`
- **确凿证据**：`07-增量诊断/20261207-0108-跨队列IOSurface与Syphon同步修复/v9hdr10sync_v4.m`（L340–L344）`is_xq_iosurf_fourcc` 仅匹配 `'RGhA'`/`'BGRA'`/`'AR24'` 且仅 Hook `setFragmentTexture*`。双队列重负载实测：`BGRA_frag = 0/20`，而 `'x420'`（P010）复现 `2/20`（同场景 `'420v'` 亦复现 `8/24`）、`BGRA_vtxOnly` 复现 `1/20` 读脏。
- **触发条件**：多队列 Metal 管线无 `MTLEvent` 传递 `CVPixelBuffer`（`420v`/`420f`/`x420`/`xf20`/`2vuy`）或顶点阶段采样跨队列 `IOSurface`。
- **最小副作用修复建议**：`is_xq_iosurf_fourcc` 补齐上述 5 种 YUV FourCC，并补齐 `setVertexTexture:atIndex:` / `setVertexTextures:withRange:` Hook。

### [P1-5] 【已实测确认】`v9mtlinitfix v4.1` 进程豁免过窄 + `autoload v5` 对全桌面 GUI 进程注入 ~18 MB 编解码库
- **确凿证据**：
  1. `v9mtlinitfix_v4_1.m`（L204–L226）用精确 `strcmp` 匹配 `SecurityAgent`/`Dock` 等，实测 `SCIM_Extension`（中文输入法）、`CursorUIViewService`、`TextInputSwitcher`、`SecurityAgentHelper-x86_64`、`DockHelper`、`LockScreenSettingsExtension` 均未被豁免且激活 `BCS0` Hook；
  2. `v9av1_autoload_v5.c`（L95–L102）`dlsym(RTLD_DEFAULT, "VTRegisterVideoDecoderWithInfo")` 命中共享缓存，致 `Finder`/`Terminal`/`SCIM_Extension`/`ASUS*` 状态栏常驻工具均映射 `16.1 MB libavcodec.62.dylib` 等全套 10 个 dylib。
- **触发条件**：日常打字切输入法、锁屏/弹窗辅助进程及任意 AppKit 应用启动。
- **最小副作用修复建议**：`is_denied_process` 改用前缀匹配覆盖 `SecurityAgent*`/`Dock*`/`LockScreen*`/`ScreenSaver*`/`TextInput*`/`ControlCenter*` 并加入 `SCIM_Extension`/`TCIM_Extension`/`CursorUIViewService`/`ViewBridgeAuxiliary`；`autoload` 排除纯 UI 辅助进程与 `ASUS*` 状态栏工具。

### [P1-6] 【实测 + 静态确认】`v9mtlinitfix v4.1` 三处并发/边界缺口
- **确凿证据**：① `v9mtlinitfix_v4_1.m` L655 `MTLStoreActionDontCare` 直接返回，导致仅写 Fragment SSBO 的 Pass 漏置 `has_rcs_write`（实测 `drains_delta=0`）；② 连续 3s `>120 drains/s` 触发 10s 熔断冷却（保 `recoveryCount=0`，但冷却期有损跳过同步）；③ `g_q_inflight[128]` 每队列仅单槽位，多线程同队列 `commit` 存在 `committed==0` 覆写盲窗。
- **最小副作用修复建议**：RenderPass 绑定可写 Buffer/Texture 时同步置 `has_rcs_write=1`；改为每队列按引擎原子在途计数；待 **P0-1** 落地后可放宽熔断阈值至 `240/s`。

### [P1-7] 【已实测确认】`itlwm_lqmint=15` 被 `|delta_rssi| >= 3 dB` 快速通道频繁击穿
- **确凿证据**：5GHz Wi-Fi 实测 15 分钟统一日志录得 **760 条** `APPLE80211_M_RSSI_CHANGED`（`-39 <-> -33 dBm` 跳变，最短间隔 `0.382s`，折合 ~1,520 次/小时）。
- **最小副作用修复建议**：在 `ForbiddenItlwm` `WCL.cpp` 上报前增加 4 样本平滑（EMA）或 `3s` 最小突发间隔（`<-75 dBm` 弱信号漫游除外）。

### [P1-8] 【静态扫描 + 日志实证】第三方 App 跨 API 管线与 `Codex (Aperitif)` 触发 `WindowServer` 54% CPU 超限
- **确凿证据**：
  1. `/Applications` 全量 Mach-O 扫描：仅 `Telegram` 与 `OBS (Syphon)` 存在 `_glFlush` 无 `_glFinish`（均已由 `v9hdr10sync v3/v4` 覆盖）；调用 `_CGLTexImageIOSurface2D` 的非 ANGLE 模块为 `WeChat.app`（`TXLiteAVSDK_TRTC_Mac`）、`VLC.app`（`libglconv_cvpx_plugin.dylib`）、`BaiduNetdisk.app`（`libplayer.dylib`）；`ChatGPT.app`/`Edge.app` 含 `libvulkan.dylib`；Office `ai.framework` 含独立 `MTLCommandQueue`。
  2. `WindowServer_2026-12-06-182816.cpu_resource.diag` 与 `WindowServer_2026-12-07-110933.cpu_resource.diag` 均归因 `Codex (Aperitif)`（167s 平均 `54%` CPU，因被 `antigravity-gpu-guard` `exclude.txt` 完全豁免）。
- **最小副作用修复建议**：配合 **P1-4** 覆盖 YUV `IOSurface`；对 `com.openai.codex` 保留 Graphite 但单独注入 `--force-gpu-mem-available-mb=256` 限制合成器负载。

### [P1-9] 【已实测确认】`20261206-1818` 版 `k3502za_ota_restore.sh` 未同步 `v4.1`/`v4`，OTA 后 `--apply` 会静默降级回 `v3`
- **确凿证据**：`k3502za_ota_restore.sh`（L38–L43）仍指向基线旧 `v3`（`43,712 B`/`48,656 B`），`--dry-run` 仅验 `codesign -v` 误判 `[OK]`。
- **最小副作用修复建议**：更新复原源指向新版 `v4.2`/`v4.1` 并改为强制 SHA-256 校验。

---

## 三、P2 低危隐患与运维边界项

- **[P2-1 | 临时文件名重签致 `-32 B` 哈希漂移 + 11 个隐藏备份堆积]**：旧安装脚本对 `.libv9*`/`.tmp-*` 执行无 `-i` 的 `codesign -f -s -`，将临时文件名写入 `CodeDirectory Identifier`，致线上 7 个自研库比构建产物均少 `32 B`、SHA-256 全漂移；`V9AV1/` 内留存 11 个 `.backup-before-*`。*建议*：统一 `LC_ALL=en_US.UTF-8 codesign -f -s - -i org.local.k3502za.<name>` 并整理线上备份。
- **[P2-2 | `libxedrv.dylib` 无条件写 `/tmp/xedrv-<prog>.log` 引发沙盒拒绝噪音]**：在强沙盒进程（`WebKit.GPU`/`iconservicesagent`）内持续触发 `sandboxd` `file-write-create` 拒绝（单会话 64+ 次）。*建议*：改为仅 `getenv("XEDRV_LOG")` 时开启日志。
- **[P2-3 | `xe.bundle` 编译期日志与 `amfid` 告警噪音]**：`MTLCompilerService` 加载 `xe.bundle` 每次产生 4 条 `amfid Code=-423` 及 `xe-dump 1 bc ...`（约 3,252 行/小时）。*建议*：随 **P0-2** 补 LVPass 白名单并按需静音 `xe-dump`。
- **[P2-4 | 9 份 `.shutdownStall` 关机阻塞全为原生服务，0 份涉 GPU/kext]**：近 4 天 9 份 `shutdown_stall` 均卡在 `UsageTrackingAgent` (`5/9`)、`translationd` (`3/9`)、`findmydeviced` (`2/9`)，旧版 `user_shutdown_cleanup.c` 尚未纳入 `UsageTrackingAgent`/`translationd`。
- **[P2-5 | 历史 `.spin` / `.hang` 核销]**：`WindowServer_2026-12-07-115605.spin` + `.ips` 系旧 `v4.0` 未豁免 `SecurityAgent [404]` 卡在 `IntelMTLBlitFunctions::execute` 所致（`v4.1` 已消除）；`Safari_2026-12-04-011832.hang` 系开机 64s 冷启动 I/O 争用 `5.14s`，无 GPU 异常。

---

## 四、已实测通过的安全项汇总 & 审计时四方版本漂移矩阵

### 4.1 已实测安全项
- **健康体检与内置 EFI**：`k3502za_health_check.sh --full` 实测 **`PASS=52, WARN=0, FAIL=0`**，全部核心 Kext UUID 与 `v17` 基线 100% 吻合。
- **`BCS0` 高频稳态与冷门 Metal 路径**：
  - 30s `SplitCB` 高频压测（`4,121` 轮 `~200 pairs/s`）：**`0/4,121` 错误**，`bcs_idlw=0`，`recoveryCount=0`；
  - 30s `SameCB`（`Private`/`IOSurface`）：`0` 错误；`>210/s` 突发熔断冷却与自动恢复正常，零 `Signature: 2800`；
  - `Compute <-> Vertex/Index/Indirect/SSBO <-> Render`、`Stencil8` (`0x5A`)、`MTLHeap` 资源别名 (`0x778899AA`)、单队列 4×20 多线程并发 `commit` (`80/80`)、`OnDeviceModelService` 护盾全部通过。
- **多媒体多引擎并发（`VCS0 + RCS0 + CCS0`）**：
  - `VTIsHardwareDecodeSupported` 四格式全亮（`AV1/VP9/HEVC/H264 = 1`）；
  - 8 线程并发压测（4K AV1 10-bit / VP9 8-bit / HEVC 10-bit / H.264 8-bit 四路硬解 + H.264 1080p / HEVC 4K 8-bit / HEVC 1080p 10-bit P010 三路硬编回解校验 + Metal `RCS0+CCS0+CoreImage` 720p）全部 **0 丢帧、0 报错**，`async_media_defers +900` 零互锁，退出后 GART 回落至基线、`surfaceCount 15 -> 15`（零泄漏）、`recoveryCount = 0`。
- **S0ix 睡眠、唤醒与外设**：9.55h 插电过夜深睡（`100% -> 100%`）、40m 电池睡眠蓝牙防弹醒守护（`k3502za-bt-sleep-guard` 精准关开蓝牙）、两轮真实 S0ix 睡醒 `K3502ZAPS2Guard 1.1.0` 自愈通过，音频/数字麦/风扇/背光/指纹零异常断言。
- **强沙盒、AMFI 与 TCC**：原生 TCC 完整生效，`WebKit.GPU`、`Photo Booth`、`QuickTime`、`VTDecoderXPCService` 沙盒内加载 `V9AV1` 与签名校验全部通过。

### 4.2 审计时四方版本漂移矩阵（SHA-256 前 16 位）

| 组件 | 审计时线上 `/Library/...`（SHA-256 / 大小 / Identifier） | `v17` 基线归档 | `07-增量诊断` 构建源 | 旧 `ota_restore --dry-run` |
|---|---|---|---|---|
| `libv9mtlinitfix.dylib` | `945aaa793715359f` / `59,504` / `.libv9mtlinitfix.dylib` | `1f55919ba1b03682` (**v3**) | `9c5e003f99c790f6` (`59,536`, v4.1) | 误判 `[OK]`，**OTA 回退 v3 (P1-9)** |
| `libv9hdr10sync.dylib` | `f21439d0928267d9` / `65,664` / `.libv9hdr10sync.dylib` | `9e2ad228af915deb` (**v3**) | `bf8d1acb3085e043` (`65,696`, v4) | 误判 `[OK]`，**OTA 回退 v3 (P1-9)** |
| `libv9av1_autoload.dylib` | `7c4d609d878d68bd` / `35,952` / `.tmp-libv9av1_autoload` | 一致 | `68c27c10dc691ddf` (`35,984`, v5) | 报 `src != live` 重复重签 (P2-1) |
| `libv9hevcenc.dylib` | `6fa43709c8020b66` / `136,064` / `.tmp-libv9hevcenc` | 一致 | `b476121074f8e7d7` (`136,096`, v3) | 报 `src != live` 重复重签 (P2-1) |
| `libv9h264enc.dylib` | `639861c3c860f025` / `123,488` / `.tmp-libv9h264enc` | 一致 | `25f57e01f8be0e47` (`123,520`) | 报 `src != live` 重复重签 (P2-1) |
| `vulkan_av1` / `ixdec` / `MTL/GL/VA` | `cc80f3eb...` / `0935fae8...` / `995d744a...` | 全部字节级一致 | — | `[OK]` 正常 |
| `/System/Library/Caches/xe.bundle` | 7 个编译器库（~52.8 MB） | **完全缺失** | 早期快照散落 | **完全未覆盖 (P0-2)** |

---

## 五、后续三步修复落地索引（2026-12-08 已完成构建与校验）

1. **第一步（用户态补丁加固：P0-3 / P1-1 / P1-2 / P1-4 / P1-5 / P2-1）**：
   - 目录：`07-增量诊断/20261208-1102-Metal与IOSurface同步审计修复-v4_2与v4_1/`
   - 产物：`libv9mtlinitfix.dylib v4.2`（`0a044f3de472707e...`）、`libv9hdr10sync.dylib v4.1`（`2310d640ed3d6ef4...`），14/14 专项 + 21/21 既有回归全通。
2. **第二步（灾备闭环：P0-2 / P1-9 / P2-1 / P2-4）**：
   - 目录：`07-增量诊断/20261208-1352-灾备闭环-xebundle归档与体检复原清理升级/`
   - 产物：`xe.bundle` 完整归档（`20/20 SHA-256 OK`）、新版 `k3502za_health_check.sh` 与 `k3502za_ota_restore.sh`、`user_shutdown_cleanup` v2（`4474989c1ea355a9...`）。
3. **第三步（内核固化：P0-1 / P0-2）**：
   - 目录：`07-增量诊断/20261208-1355-内核固化-NootedGreen-v9q与K3502ZALVPass-1.0.3/`
   - 产物：`NootedGreenK3502ZASingleELV9q.kext`（UUID `A4621436-5CFF-3C0D-99B6-FFE07ED78E29`）、`K3502ZALVPass.kext 1.0.3`（UUID `E575B8D9-2FAA-3F0E-BE5A-174F8408C129`）及 `deploy_step3_efi.py`。
