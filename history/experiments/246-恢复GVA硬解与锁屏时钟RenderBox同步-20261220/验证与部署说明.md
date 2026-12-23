# 246 — 恢复 AppleGVA H.264/HEVC 硬解与锁屏液态玻璃时钟 RenderBox 同步（验证与部署说明）

- **日期**：2026-12-20
- **工作目录**：`246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/`
- **当前线上基线**：`ASUS-K3502ZA-20261220-v29`（`NootedGreenK3502ZAV28OrphanCap.kext` + `libv9hdr10sync.dylib v4.9` + `libv9av1_autoload.dylib v6`）
- **基线保护**：全程未修改 `01-当前已验证基线/`、内置 EFI、外置 U 盘或线上 `/Library/GPUBundles/`。

---

## 1. 两项修复内容

### 修复 1（内核）：`NootedGreenK3502ZAV29GvaFix.kext`
- **改动文件**：新增 [ASUSPciConfigPolicy.hpp](kernel/source/ASUSPciConfigPolicy.hpp)，微调 [kern_green.cpp](kernel/source/kern_green.cpp)（完整 diff 见 [v29GvaFix-from-v28OrphanCap.diff](kernel/deploy/v29GvaFix-from-v28OrphanCap.diff)）。
- **核心修正**：在 `NGreen::configRead32()` 中，对 `offset == kIOPCIConfigVendorID (0x00)` 与 `offset == kIOPCIConfigDeviceID (0x02)` 统一保留低 16 位 VendorID（`0x8086`）并仅替换高 16 位为 `device-id`（`0x9a49`），消除自 `44-v9bf`（K11）引入的 `0x9a499a49` 损坏，使 `IntelAccelerator + 0x1118` 与 `IGAccelDevice::get_hw_caps()` 恢复返回 **`0x9a498086`**，从而恢复 `AppleIntelTGLGraphicsVADriver` 全部 H.264 / HEVC 硬件解码。
- **只读自检标记**：在 IORegistry 根节点发布 `asus-gva-pci-read32-fix = "v29-aligned-hi16"`。
- **构建产物**：
  - [NootedGreenK3502ZAV29GvaFix.kext](kernel/candidate-build/NootedGreenK3502ZAV29GvaFix.kext)（UUID `A53FFF75-3847-3485-9E1F-78540916611B`，主二进制 SHA-256 `8bf9cb344e79d60ef0914ca64871a880926217d8b51cc4e3122b8fc63ff60ee4`，`codesign --verify --deep --strict` PASS）。
  - EFI `config.gvafix.plist`（SHA-256 `071d6cb1ca0c022d69a71d11a0dcb4d96fe1fd2a873aed4d48eadd4bc8e1f789`）：仅替换 `Kernel/Add[30].BundlePath`，21 项启动参数零改动，`ocvalidate` 与原基线完全一致。

### 修复 2（用户态）：`libv9hdr10sync.dylib v4.10` + `libv9av1_autoload.dylib v6.1`
- **`libv9hdr10sync.dylib v4.10`**（[v9hdr10sync_v4_10.m](userland/source/v9hdr10sync_v4_10.m)，diff 见 [hdr10-v49-to-v410.diff](userland/deploy/hdr10-v49-to-v410.diff)）：
  - 队列自动同步新增 **`"RenderBox"`** / **`"com.apple.RenderBox*"`**（覆盖 macOS 26 锁屏大时钟 `LUI2GlassTextView` 与全系统 SwiftUI 液态玻璃的 `'l10r'` `IOSurface` 异步提交，带独立热开关 `/tmp/v9renderbox-sync-disable` 与 `V9RENDERBOX_SYNC_DISABLE=1`，仍具备 `encodeWaitForEvent` 反死锁保护）；
  - `g_is_system_compositor` 仅排除 `"WindowServer"`，不再误将普通优先级的 `"loginwindow"` 视作合成器；
  - 新增导出遥测 `v9hdr10sync_get_v410_stats(renderbox_waits, renderbox_skips)`，完整保留 7 项旧 ABI 与零 `QuartzCore`/`CoreGraphics`/`OpenGL` 依赖；
  - 产物 SHA-256：`105eaad5c6a173ef65bd0f2e99bea5827bbec0f4582b7058d04275bfc427120c`（`93,088 B`，`codesign --verify --strict` PASS）。
- **`libv9av1_autoload.dylib v6.1`**（[v9av1_autoload_v6_1.c](userland/source/v9av1_autoload_v6_1.c)，diff 见 [autoload-v6-to-v61.diff](userland/deploy/autoload-v6-to-v61.diff)）：
  - 保持 `"loginwindow"` 继续跳过 `libv9mtlinitfix.dylib`、AV1 解码器与 H.264/HEVC 编码器，仅放行 `load_hdr10_sync()`（附应急开关 `/tmp/v9hdr10-loginwindow-disable` / `V9HDR10_LOGINWINDOW_DISABLE=1`）；
  - 完整保留 `v9av1_autoload_version() == 6` 与 `v9av1_ensure_registered()` 双导出符号及仅链接 `libSystem.B.dylib`；
  - 产物 SHA-256：`50dbcbcb3da0663d48b0362d2ec054ff26ff156f158ad87ee0007a1a5c461713`（`17,568 B`，`codesign --verify --strict` PASS）。

---

## 2. 离线消毒器与实机隔离 A/B 验收结果

1. **内核策略单元测试**：
   - `test_pci_config_read32`（`-O2` / `ASan+UBSan`）：**ALL PASS**（验证 `0x00`/`0x02` 均产出 `0x9a498086`、已伪装值不破坏、`VADriver` 白名单命中、无关偏移零改动）。
   - `test_orphan_cap`（`-O2`）：**PASS**（`6/6` `XE-ORPHANCAP` 回归不变）。
2. **用户态离线消毒器测试**：
   - `test_hdr10_v410_unit`（`-O2` / `ASan+UBSan` / `TSan`）：**3/3 PASS**（`cg_waits=2, cg_skips=1, rb_waits=2, rb_skips=1, sched_up=1, pres_def=5, pres_dir=1, dr_inst=1`，0 内存错、0 数据竞争）。
   - `test_autoload_v6_1_unit`（`-O2` / `ASan+UBSan`）：**2/2 PASS**（验证 `loginwindow` 仅放行 `hdr10sync` 且支持独立开关，其余守护进程保持原拒载列表）。
3. **实机隔离 A/B 验收（[live_ab_v410.log](userland/tests/live_ab_v410.log)）**：
   - **真实 macOS 26 锁屏大时钟（`LUI2BigTimeViewController` / `RenderBox` `'l10r'`）**：
     - 线上 `v4.9` 基线：`rb_w = 0`（0 次同步）
     - 候选 `v4.10` 隔离注入：**`rb_w = 42, rb_sk = 0`**（全部 42 笔 `RenderBox` `'l10r'` 提交 100% 同步）
     - `V9RENDERBOX_SYNC_DISABLE=1` 开关：**`rb_w = 0`**
   - **双进程 `RenderBox` `'l10r'` 跨进程直读竞态 A/B**：
     - 线上 `v4.9` 基线：**`bad = 28/30, full_black = 28/30`**（`rb_w = 0`）
     - 候选 `v4.10` 隔离注入：**`bad = 0/30, full_black = 0/30`**（`rb_w = 30, rb_sk = 0`）
   - **`v4.9` 全套回归（Modes A–G）**：**`ALL_V49_LIVE_CHECKS_PASS`**（Mode A–E 全 `0` 脏帧/抢跑，Mode F 死锁检查 `0.23 ms`，`rec_801_seen = 0`、`csb_sem_fix_abort = 0`）。
4. **原子部署离线演练与只读预检**：
   - `deploy_gvafix.py simulate`：**PASS**（安装 + 回滚字节级校验通过，内置 EFI 零触碰）。
   - `deploy_userland_v410.py simulate` + `preflight`：**PASS**（双库原子互换 + 回滚通过，线上确认为纯净 v29 基线）。

---

## 3. 原子安装、热开关与一键回滚命令（需用户授权后执行）

```bash
# 1. 原子安装用户态双库（自动备份 v4.9 + v6 至 /Library/Application Support/K3502ZA-RenderBoxSync-v410-20261220/）
sudo python3 246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/deploy/deploy_userland_v410.py apply

# 2. 原子安装内核 kext 至内置 NVMe EFI（按 GPT/Volume UUID 锁定，保留 V28OrphanCap 及 config.before-gvafix-20261220.plist）
sudo python3 246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/kernel/deploy/deploy_gvafix.py install

# 3. 手动重启系统后验收：
#    - ioreg -rn IOResources | grep -E "asus-gva-pci-read32-fix|asus-orphan-cap-state"
#    - verify_strict_hardware_video hevc & h264（预期双项 HW=YES status=0）
#    - lsof -p $(pgrep loginwindow) | grep v9hdr10sync（预期已加载且未加载 v9mtlinitfix）
#    - 睡醒锁屏复测动态壁纸流畅度与时钟显示

# 独立热停用开关（无需重启/回滚）
touch /tmp/v9renderbox-sync-disable      # 停用 RenderBox 队列同步（~2.15s 生效）
touch /tmp/v9hdr10-loginwindow-disable   # 停用 loginwindow 加载 hdr10sync（下次重启生效）

# 一键原子回滚至 v29（按组件独立可逆）
sudo python3 246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/deploy/deploy_userland_v410.py rollback
sudo python3 246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/kernel/deploy/deploy_gvafix.py rollback
```

---

## 4. 重启后实机验收记录（2026-12-20 19:36–19:39）

- **启动会话 UUID**：`FA31A06D-FBD1-4C49-8BF5-6132F23C4109`（完整日志见 [reboot_verify_246.log](reboot_verify_246.log)）
- **内核运行态与 IORegistry**：
  - `asus-gva-pci-read32-fix = "v29-aligned-hi16"`
  - `asus-orphan-cap-state = "applied origMax=10737418240 origTo=4800 capMax=0 capTo=120 ret=1"`
  - `asus-bcs-wake-source-build = "v26-v9bf3-bcs5-ctx2-lean"`、`asus-ui-timeout-build = "ui-timeout-v9bf3-ccs6"`
  - `IGAccelDevice::get_hw_caps()`（selector `0xb`）：`buf[8] = 0x9a498086`（修复前 `0x9a499a49`）
- **H.264 / HEVC 全链路硬解恢复**：
  - `verify_strict_hardware_video hevc`：**`STRICT_HW_ROUNDTRIP=PASS`**（`strict decoder HW=YES status=0`，`Y=55.25 dB`、`UV=57.33 dB`）
  - `verify_strict_hardware_video h264`：**`STRICT_HW_ROUNDTRIP=PASS`**（`strict decoder HW=YES status=0`，`Y=48.12 dB`、`UV=42.69 dB`）
  - `vt_hwdecode_test`：H.264 & HEVC 双项 `HW-default=PASS`、`HW-BGRA=PASS`、`12/12 errs=0`、PSNR `999.00 dB`（与软解逐像素一致）
  - **线上真实锁屏 4K 10-bit HEVC 动态壁纸（`C7AD3D0A-7EDF-412C-A237-B3C9D27381A1.mov`，`3840×2160 x420 Main 10 L6.1`）**：**`usingHW=YES`，`30/30` 帧硬解成功，`0` 错误，总耗时 `181.0 ms`（`6.03 ms/帧`，`165.7 fps`）**
- **用户态 `v4.10` + `v6.1` 自然加载实测（无 `DYLD_INSERT_LIBRARIES`）**：
  - 线上哈希与严格签名校验通过：`libv9hdr10sync.dylib` (`105eaad5...`)、`libv9av1_autoload.dylib` (`50dbcbcb...`)
  - `loginwindow[221]` 实测已精确加载 `libv9hdr10sync.dylib`，且继续排除 `libv9mtlinitfix.dylib` / AV1 / 编码器
  - `test_xproc_renderbox_live --expect-clean`：**`bad=0/30, full_black=0/30`**（修复前 `28/30` 纯黑）
  - `test_xproc_v49_live --expect-clean`：**`ALL_V49_LIVE_CHECKS_PASS`**（Mode A–E 全 `0` 脏帧，Mode F 死锁检查 `0.40 ms`）
  - 统一日志确认 `v9hdr10sync v4.10` `renderbox_sync` / `cgiosurf_sync` 已在系统进程（`iconservicesagent`、`WebKit.GPU`、`Terminal`、测试进程）自然生效，`WindowServer` 保持 `sys=1` 零开销排除
- **GPU 健康度**：全程 `recoveryCount = 0`、`debug.xepm.rec_801_seen = 0`、`debug.xepm.csb_sem_fix_abort = 0`、0 项 `GVA ERROR`。
