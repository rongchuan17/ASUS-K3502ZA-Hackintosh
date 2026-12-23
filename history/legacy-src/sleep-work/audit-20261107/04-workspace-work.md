# 04 — `work/` 实验区只读审计

- 审计对象：`/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/`
- 审计时间：2026-11-07 00:20–00:45（Asia/Shanghai）
- 方法：目录/文件清单 → 逐目录读取结论、判读、操作、回执类文档 → 用 `pmset -g log`、`ioreg`、`kmutil showloaded` 只读交叉核对 → 提取 `manifest-*.json` 的 `GEN_PMCON_A`、WDT、CMOS AIE/SET 字段并按时间排列。
- 约束：只读；未改 EFI；未执行睡眠/重启/关机；未使用 `sudo`；只写本文件。
- 说明：本审计另外读取了当前 IORegistry 与当前 `pmset -g log`（均只读），用于核对“当前状态”和 23:58 那一轮；没有运行 `read_probe.py` 或任何会访问硬件的探针。

---

## 0. 一页结论

1. **目录规模**：15 个实验/工具目录、3 个根级 md + 1 个会话转录、10 个 `src/probe/dumps/manifest-*.json`。真正有睡眠动作记录的轮次约 19–20 次。
2. **macOS 成功进入并正常恢复 S3：0 次。** 所有“boot UUID 不变”的记录都发生在 15 秒 dark wake 窗口内，属于**睡眠被取消/dark wake**，不是真实 S3；详见 §6。
3. **唯一有 LED 秒表的 S3 驻留证据只有 17:25 轮**：`Entering Sleep 17:25:30 → LED 灭 17:25:36.18 → LED 亮 17:25:40.10`，驻留 3.92 s。其余轮 `Entering Sleep → 新内核` 分布在 30–36 s、60 s、97 s、125 s，**不是同一时间模型**；v2 第二轮和 23:58 轮更像“关机后手动开机”，不是 4 秒自动复位。
4. **已排除或已判定不足以修复**：PCH CWDT（EN=0/STS=0）、VirtualSMC `watchdog=0`、`hibernatemode 25`、`hibernatemode 0 + standby 0 + 删 sleepimage`、外置介质、v71 诊断 MMIO 读、EC0 `_PRW` 单独补 GPE 0x6E；末次 PM1 写前 WBINVD 候选**未修好**，但 thunk 是否执行未证。
5. **仍未排除**：GPU 无加速对照（仍无合格对照）；平台 S3 的具体 ACPI 动作；`AppleACPIEC` 的 `prepareForSystemSleepPhase1/2` 是否执行；RTC 闹钟是否真的写入 CMOS（AIE=0 证据不足）。
6. **EC vendor 写方向**：v3 钩子确实 inert（无 `skip-count`；文档据 `CommandCount=2` 推断 `0x173 bit0=0` 使 `handleSystemStateTransition` 提前返回）；v1/v2 钩错函数或没有执行证据。**不能据此推出“macOS 从来不写 0x10/0x14/0x16/0x68”**，因为 phase1/phase2 是另一条路径，是否执行没有运行时证据。
7. **最可靠的有效对照**：同机 Linux deep S3（多次成功，boot_id 不变，`suspend_stats` 递增）；“正常重启 vs 睡眠失败”的 GEN_PMCON 对照；各单变量注入的负对照（`watchdog=0`、`hib25`、`_PRW` 等）。**没有有效的无 GPU 加速对照。**
8. **与最新总结的主要矛盾**：3.92 s 被过度泛化；“HID 1–2 s 存活”的机制不准确（实际是睡眠在 dark wake 阶段被取消）；“macOS 根本不写 EC”过强；`SMC cause 5` 不特异；根目录旧文档仍把 `0x1F` 归因给 EC/BIOS。
9. **与最新总结的主要遗漏**：WBINVD/cache-flush、v71 quiet MMIO、`ec-deepsleep` v1/v2（`fECSupportsDeepSleep` 阈值补丁）、`watchdog=0`、外置介质、T+23 短窗口 RTC 闹钟、21:23/22:00 取消睡眠、23:58 轮证据、Linux s2idle 的证据路径。
10. **当前状态核对（只读）**：boot `A724CC88-C8B2-4D39-A750-6D873C513C97`；NootedGreen `8F881622-…`（v3）；config SHA256 `bc4739b1…`；EC0 `acpi-wake-gpe=110`；`hibernatemode 0 / standby 0 / powernap 0 / proximitywake 0 / womp 0`；`/var/vm` 空；`GEN_PMCON_A=0xd8da3879`；CMOS `AIE=0/SET=0`；WDT `EN=0/TOV=0/STS=0`。与总结 §7 基本一致，但总结未列 config 哈希与当前 GPE0_EN 掩码。

---

## 1. 目录树与文件清单

### 1.1 顶层目录

| 目录 | 文件数 | 体积 | 最新文件时间 | 性质 |
|---|---:|---:|---|---|
| `ec-deepsleep-20261105/` | 134 | 12.5 MB | 11-05 11:30 | 构建 + 普通启动 + 候选 v1 |
| `ec-deepsleep-v2-20261105/` | 169 | 23.6 MB | 11-05 12:29 | 构建 + 普通启动 + 2 次睡眠 |
| `ec-sleep-skip-20261106/` | 50 | 7.8 MB | 11-06 23:46 | EC vendor-write 跳过 v1/v2/v3 + 4 轮测试（5 次睡眠） |
| `hib25-对照-20261104/` | 7 | 28 KB | 11-04 19:59 | hibernatemode 25 对照 |
| `install-20261104-113937/` | 1 | 40 KB | 11-04 11:39 | 仅 config 备份 |
| `install-probe-v3-20261104/` | 4 | 80 KB | 11-04 18:56 | 只读探针安装史 |
| `install-v2-20261104-123907/` | 1 | 40 KB | 11-04 12:39 | 仅 config 备份（与上一项字节相同） |
| `linux-ec-trace-kit-20261105/` | 5 | 20 KB | 11-05 12:30 | Linux 采集包（未在 Linux 执行） |
| `linux-ec-对照/` | 30 | 320 KB | 11-06 18:22 | Linux EC dump / deep S3 / 反汇编结论 |
| `linux-pmio-20261106/` | 48 | 1.0 MB | 11-06 20:25 | Linux PMIO/EC 睡前写序列 |
| `s3-cache-flush-20261105/` | 112 | 15.5 MB | 11-05 16:42 | 末次 PM1 写前 WBINVD 候选 |
| `s3-exit-audit-20261105/` | 1 | 12 KB | 11-06 02:18 | 纯离线审计 |
| `s3-wake-arm-audit-20261106/` | 58 | 828 KB | 11-06 21:02 | 唤醒源审计 + 3 次睡眠 + 2 个探针 |
| `v71-quiet-mmio-20261105/` | 108 | 15.6 MB | 11-05 16:17 | v71 诊断 MMIO quiet 候选 |
| `watchdog0-对照-20261105/` | 4 | 52 KB | 11-05 19:42 | VirtualSMC watchdog=0 对照 |

### 1.2 各目录判读相关文件（文件名 / 大小 / 时间）

> 只列判读直接依赖的文档、JSON、回执与小体积 raw；`root.raw`、`accel.raw`、`after-sleep-power.raw` 等大文件在对应小节单独说明。

**`ec-deepsleep-20261105/`**
- `进展与启动验证.md` 3,864 B 11-05 11:20
- `patch-verification.json` 326 B 11-05 11:17
- `candidate-build/result.json` 765 B 11-05 11:17
- `ordinary-boot-probe/manifest-20261105-112553.json` 1,071 B 11-05 11:25
- `boot-check-20261105-112513/summary.json` 2,331 B 11-05 11:30
- `efi-before/config.plist` 40,611 B 11-04 18:04；`efi-before/NootedGreen` 692,336 B 11-03 21:05

**`ec-deepsleep-v2-20261105/`**
- `进展与验证.md` 3,367 B 11-05 12:26
- `本轮结论与后续.md` 3,910 B 11-05 12:29
- `sleep-test-1.json` 1,795 B 11-05 12:18
- `sleep-test-2.json` 2,881 B 11-05 12:25
- `sleep2-result.json` 1,216 B 11-05 12:25
- `disable-receipt.json` 526 B 11-05 12:25
- `boot-check-20261105-113458/summary.json` 2,328 B 11-05 11:35
- `boot-check-20261105-121629/summary.json` 2,168 B 11-05 12:18
- `boot-check-20261105-122420/summary.json` 2,090 B 11-05 12:24
- `after-sleep-1-probe/manifest-20261105-121637.json` 1,073 B 11-05 12:16
- `after-sleep-2-probe/manifest-20261105-122417.json` 1,073 B 11-05 12:24

**`ec-sleep-skip-20261106/`**
- `v3-真实睡眠入口与安装.md` 2,880 B 11-06 22:00
- `sleep-test-20261106/结果与判读.md` 1,862 B 11-06 21:25
- `sleep-test-v2-20261106/结果与判读.md` 2,069 B 11-06 21:53
- `sleep-test-v3-20261106/结果与判读.md` 5,274 B 11-06 22:16
- `sleep-test-hibernate-off-20261106/结果与判读.md` 2,605 B 11-06 23:46
- `install-20261106-211438/receipt.txt` 821 B 11-06 21:14
- `install2-20261106-211924/receipt.txt` 586 B 11-06 21:19
- `install3-20261106-213315/receipt.txt` 582 B 11-06 21:33
- `install4-20261106-215503/receipt.txt` 627 B 11-06 21:55

**`hib25-对照-20261104/`**
- `pmset-before.txt` 919 B 11-04 19:00；`pmset-after.txt` 920 B 19:03；`pmset-restored.txt` 919 B 19:52
- `测试步骤.md` 1,402 B 19:03；`本轮结论.md` 1,728 B 19:48；`按键观察结论与下一阶段.md` 1,932 B 19:59

**`install-20261104-113937/`**
- `config.plist.bak` 40,057 B 11-04 11:39（SHA256 `3c09df02…`）

**`install-v2-20261104-123907/`**
- `config.plist.bak` 40,057 B 11-04 12:39（SHA256 `3c09df02…`，与上一项完全相同）

**`install-probe-v3-20261104/`**
- `安装收据-v3.0.md` 1,905 B 11-04 16:39
- `安装收据.md` 7,443 B 11-04 18:56（含 v3.1 panic、v3.2 未加载、v3.3 成功）
- `config.plist.bak` 40,559 B 11-04 15:21（`422ed1db…`）
- `ASUSResetProbe.v2.bak` 27,664 B 11-04 15:21

**`linux-ec-trace-kit-20261105/`**
- `使用说明.txt` 1,448 B 11-05 12:28
- `asus-ec-trace-qualify.sh` 3,659 B 12:28
- `run.sh` 769 B 12:28
- `asus-ec-qualify-same-dir.sh` 3,780 B 12:30
- 上级 `linux-ec-trace-kit-deploy-receipt.json` 661 B 12:28；`...deploy.py` 1,494 B 12:28

**`linux-ec-对照/`**
- `三方对比结论-20261104.md` 7,852 B 11-05 14:02
- `deep-S3跟踪结论-20261105.md` 1,809 B 11-05 14:02
- `S3交接边界对照-20261105.md` 3,207 B 11-05 14:03
- `EC事件路径审计结论-20261105.md` 1,799 B 11-05 00:45
- `S3末次PM1写入前缓存写回-候选设计.md` 3,255 B 11-05 16:42
- `ec-dump-20261104-122229Z/`：`ec-ram-0xFE0D0000.bin` 196,608 B 11-04 21:07；`identity.txt` 209 B；`dmesg-ec.txt` 969 B
- `ec-sleep-observe-20261104-173414Z/`：`summary.txt` 989 B 11-05 02:40；`dmesg-after.txt` 3,435 B；`t-before` 11 B；`t-after` 11 B；`mem_sleep-before.txt` 14 B；`mem_sleep-after.txt` 14 B
- `两轮重复验证-20261104/`：4 个 `.7z`，1,357–1,379 B

**`linux-pmio-20261106/`**
- `分析-Linux对照与EC-GPE-20261106.md` 4,556 B 11-06 20:25
- `README.md` 3,675 B 18:27
- `asus-pmio-sleep.sh` 11,631 B 20:07
- `asus-ec-trace.sh` 6,638 B 18:22

**`s3-cache-flush-20261105/`**
- `sleep-result.json` 764 B 11-05 16:42
- `restore-receipt.json` 305 B 16:42
- `build-console.txt` 729 B 16:26
- `after-sleep-probe.txt` 1,463 B 16:41
- `boot-check-20261105-163409/summary.json` 2,687 B 16:35（含 `late_mapping_review`）
- `after-sleep-probe/manifest-20261105-164146.json` 1,073 B 16:41
- `after-sleep-power.raw` 7,416,711 B 16:41（pmset 日志）

**`s3-exit-audit-20261105/`**
- `低层交接链路审计-20261105.md` 9,022 B 11-06 02:18

**`s3-wake-arm-audit-20261106/`**
- `审计与观测候选.md` 8,187 B 11-06 10:19
- `审计修正与驻留时间-20261106.md` 10,427 B 17:33
- `下一步-时间基线测量与30秒闹钟.md` 3,587 B 17:33
- `short-window-20261106/结果与判读.md` 3,430 B 17:39；`pmset-1735.raw` 3,378 B；`before.txt` 1,329 B；`kernel-start.txt` 184 B
- `wdt-sleep-test-20261106/结果与判读.md` 2,816 B 18:22；`before.txt` 1,110 B
- `ec-prw-sleep-test-20261106/结果与判读.md` 5,151 B 21:02；`before.txt` 1,014 B
- `cmos-install-20261106-174303/receipt.txt` 757 B 17:43
- `wdt-probe-install-20261106-175540/receipt.txt` 591 B 17:55
- `ec-prw-install-20261106-202605/receipt.txt` 562 B 20:26
- `ec-prw-ssdt/SSDT-EC-PRW.aml` 93 B 20:24；`SSDT-EC-PRW.dsl` 243 B
- `wdt-sleep-test-20261106/ec-dump/manifest-20261106-182119.json` 1,203 B 18:21（**截断，非合法 JSON**）
- `wdt-sleep-test-20261106/ec-dump2/manifest-20261106-182139.json` 1,613 B 18:21

**`v71-quiet-mmio-20261105/`**
- `sleep-result.json` 366 B 11-05 16:17
- `after-sleep-probe.txt` 1,463 B 16:16
- `after-sleep-boot.txt` 135 B 16:16
- `after-sleep-power.txt` 7,370,868 B 16:16（pmset 日志）
- `source.diff` 1,684 B 14:55
- `install.py` 2,240 B 14:55
- `boot-check-20261105-161241/summary.json` 2,111 B 16:12
- `after-sleep-probe/manifest-20261105-161643.json` 994 B 16:16

**`watchdog0-对照-20261105/`**
- `操作与判定.md` 3,717 B 11-05 19:42
- `按键回桌面后抓PM超时.md` 1,133 B 18:20
- `自动抓取PM超时.sh` 883 B 18:58
- `config.plist.bak` 40,611 B 17:40（`33a06894…` 基线）

### 1.3 根级 md / txt

| 文件 | 大小 | 时间 | 性质 |
|---|---:|---|---|
| `会话-制定现场取证推进方案-提取.txt` | 89,230 B | 11-04 11:09 | 2026-11-03 Codex 会话转录；结尾多个 agent 因额度失败，**不是实验证据** |
| `KDP传输资格深挖结论.md` | 7,584 B | 11-04 11:17 | KDP-over-USB 不可行；含一处 `0x1F` 归因错误 |
| `EC复位原因只读可行性.md` | 5,875 B | 11-04 11:23 | EC RAM/PMC 只读通道可行性 |
| `复位原因寄存器定位.md` | 3,595 B | 11-04 11:27 | GEN_PMCON 偏移 0x1020/0x1024；**位表错误，后被修正** |
| `install-v2-before-bootarg-20261104-124042.config.plist.bak` | 40,559 B | 11-04 12:40 | `422ed1db…`，加 `-asusresetprobe` 之前的备份 |

### 1.4 `src/probe/dumps/`

8 个 EC RAM dump（每个 196,608 B）+ 10 个 manifest，详见 §3。

---

## 2. 逐实验审计

### 2.1 `ec-deepsleep-20261105` — `fECSupportsDeepSleep` 阈值补丁 v1（**未做睡眠**）

- **日期**：2026-11-05 11:17–11:25。
- **目的**：把 `AppleACPIPlatform` 中 SMC Generation 阈值从 3 改成 1（指令窗口 `83 f8 03 72 54 41 c6 86 dc 01 00 00 01`，只改 `+0xA6` 的 `03→01`），使本机 `SMCGeneration=2` 也走 deep EC sleep 分支。
- **配置改动**：替换 NootedGreen（候选 UUID `5B2D8B8B-CAE1-3D59-8125-698EE57F6312`，SHA256 `7ea5d5db…`）；config 追加 `-ngreenecdeepsleep`；其余 EFI/OC 文件哈希不变。
- **结果**：普通启动 11:21:51（boot `B3019BCF-9F96-4C6E-B1A7-AB50012D4AA5`）通过六项功能/guard/风扇/加速器核对；但 `patch_applied_log_found=false`、`patch_skipped_log_found=false`，`ec_deepsleep_state` 为 `null`。**没有睡眠测试。**
- **判定**：v1 只是构建与安装验证；补丁是否 runtime 生效未证，**不构成睡眠实验**。后续 v2 文档明确写“v1 不具备睡眠测试资格”。
- **有效对照**：否。
- **回退**：被 v2 取代；`-ngreenecdeepsleep` 在 12:25 移除，v2 的 kext 保留但无参数时不动作。

### 2.2 `ec-deepsleep-v2-20261105` — 同一阈值补丁 v2，2 次睡眠

- **日期**：2026-11-05 11:30–12:25。
- **目的**：修正符号归属（注册 `AppleACPIPlatform` 的 kext load 通知，按 owning kext index 解析 `smcReadyNotifierHandler`），仍只改单字节阈值；验证 deep EC sleep 假设。
- **配置改动**：NootedGreen `2CF51524-B4B7-36F2-87D3-7B5E99C7AD75`（SHA256 `3180915c…`）；config 已含 `-ngreenecdeepsleep`；只替换 Mach-O。
- **结果**：
  - 普通启动 11:32:05（boot `201AC5CD-6A90-4AA8-AF5B-F74D7F04C9DF`）`state=applied`，`ordinary_boot_qualified=true`。
  - 第一次睡眠 11:41:03 请求 / 11:41:22 `Entering Sleep` / 11:42:18 `0x1F`；用户回忆不确定，且期间有其他启动/系统切换，**数据不可直接归因**。
  - 第二次（受控）12:18:43 请求 / 12:19:00 `Entering Sleep`；用户观察“自动关机、没有自动重启、键盘不能唤醒、按电源键开机”；新内核 12:20:37（`A43226B4-AD6D-4CDA-A26F-CA4789E7E603`），12:20:39 `Sleep failure 0x00000000 0x0000001f`；`CD58` 睡前/睡后均 `0x00`；`GEN_PMCON_A=0xd8da3879`；EC dump `12:24:17`。
- **判定**：补丁 applied 只证明指令改写，**没有观测到 `fECSupportsDeepSleep` 运行值或 `smcReady` 回调时序**；两次失败，第二次是“关机”形态而非自动重启，不能证明补丁单独改变了故障形态。实验结束。
- **有效对照**：部分。第二次是单变量受控重测；但补丁执行边界未证，第一次混淆。
- **回退**：12:25:13 移除 `-ngreenecdeepsleep`（config `2b8333ce…→33a06894…`），其余 EFI/OC 未变；kext 保留，下一次启动停用。

### 2.3 `v71-quiet-mmio-20261105` — v71 诊断 MMIO 读 quiet 化

- **日期**：2026-11-05 14:54–16:17。
- **目的**：把 `V74Ep` 诊断路径里的 `RING_EMR/ERROR_GEN6` MMIO 读移到 `v71Count<=50` 且非 quiet 的分支，测试“诊断 MMIO 读参与睡眠复位”的可能。
- **配置改动**：NootedGreen 候选 `244FC2BB-2023-311E-8909-EB569BA341BA`；config 不变（沿用 `-ngreenxefix` 作为 quiet 门控）；`source.diff` 只改 `kern_gen11.cpp` 的这段诊断。
- **结果**：普通启动 16:12（boot `292739C8-0416-40AD-9F3F-E9B135D7EB9F`）`quiet_mode=true`、六项功能正常；16:13:20 先 `Entering DarkWake`，16:13:35 `Entering Sleep`，16:14:08 新内核 `F3188DFB-E058-4B94-9CB2-8C6B4138E909`；`0x1F`；`GEN_PMCON_A=0xd8da3879`；`ECW2+0x3A=0x00`；自动重启。
- **判定**：quiet 化没有修复；只能说明“这些诊断 MMIO 读不是必要条件”，不能排除 GPU 栈的其它路径。`asus-reset-pch-mmio` 在本次及所有 manifest 中都不存在，PCH MMIO 直读通道始终未成立。
- **有效对照**：是（单变量、普通启动资格 + 失败对照），但只否定该诊断读。
- **回退**：`efi_matches_pretest_manifest=true`，已恢复测试前 EFI（kext + config）。

### 2.4 `s3-cache-flush-20261105` — 末次 PM1 写前 WBINVD

- **日期**：2026-11-05 16:26–16:42。
- **目的**：Linux ACPICA 在第二次 PM1 控制写（带 SLP_EN）前执行 `ACPI_FLUSH_CPU_CACHE`/`WBINVD`；macOS 在两次 PM1 写之间没有显式整缓存写回。用 NootedGreen 把 `AppleACPIPlatform` 调用点 `0x14b5b9a` 重定向到一个只读栈 thunk，在 `R14B==3` 且 PM1A 含 SLP_EN 时执行一次 `WBINVD`，再尾跳原函数。
- **配置改动**：NootedGreen `841317D2-BE7A-377D-8BCE-F81ECCCE9B99`；config 追加 `-ngreenasuss3flush`；原调用目标 `0x14b56b8`、rel32 `0x4fd5dc1` 校验通过。
- **结果**：普通启动 16:34（boot `317A9A03-681D-4309-AF49-3A9F5E415DBC`）`s3_cache_flush_state=applied`；但 `late_mapping_review.live_pte_walk_verified=false`。16:36:13 `Entering Sleep` → 16:36:49 新内核 `A37255B9-9E31-4656-8F80-5336BC69B6A8`（36 s）；`0x1F`；`GEN_PMCON_A=0xd8da3879`。
- **判定**：失败；**没有取得 thunk 实际执行的证据**（late PTE 未实机核对），因此只能判“候选未修好睡眠”，不能判“WBINVD 无效”。
- **有效对照**：是（单变量、applied），但执行未证。
- **回退**：16:42:24 恢复测试前 EFI（config + NootedGreen），`efi_matches_pretest_manifest=true`；运行中的候选到下次启动卸载。

### 2.5 `watchdog0-对照-20261105` — VirtualSMC `watchdog=0`

- **日期**：2026-11-05 17:40–19:42。
- **目的**：验证“SMC 关机看门狗（`SMCWatchDogTimer`，`ShutdownWatchdogEnabled=Yes`）在睡眠后约 60 s 未确认 → cause 5”的假设。
- **配置改动**：boot-args 追加 `watchdog=0`（config `33a06894…→4be342dd…`）；驱动未动。
- **结果**：17:56:06 `Entering Sleep`，17:57:33 `SMC shutdown cause 5`，17:57:34 `0x1F`；用户报告约 20 s 自动重启。外置介质清场（18:53:05 睡 → 18:54:00 cause 5）仍失败。旧文档把 87 s/55 s 当“睡眠维持时间”，后被 boot-lag 修正推翻（真实窗口约数秒）。
- **判定**：**假设证伪**（`watchdog=0` 真实关闭了 `ShutdownWatchdogEnabled` 但失败照旧）；同时“固定 60 s 定时器”推断撤销；外置介质假设撤销。该文档仍保留“`0x1F` 在 SLP_EN 前”的旧推断，**已被 `s3-exit-audit` 撤销**。
- **有效对照**：是（参数已核实生效、单变量），但时间判读无效。
- **回退**：移除 `watchdog=0`，config 回到 `33a06894…` 基线；驱动全程未动。

### 2.6 `hib25-对照-20261104` — `hibernatemode 25`

- **日期**：2026-11-04 19:00–19:59。
- **目的**：用纯休眠（写 sleepimage 后完全断电，开机走恢复）绕开 S3 内存自刷新维持段，区分“S3 特有”还是“共同收尾/恢复路径”。
- **配置改动**：AC `hibernatemode 3→25`；`pmset-before/after/restored` 只有这一行差异；其他参数零变化。
- **结果**：菜单睡眠仍自动重启；GEN_PMCON_A `0xd8da3879`（MEM_SR=0），与 S3 失败相同；第三次 dump 19:43。
- **判定**：休眠路径也失败 → 复位发生在 S3 与休眠的共同阶段（进入收尾或恢复），**不是 S3 内存自刷新特有**。早期“MEM_SR 睡眠=1、正常=0”的方向写反，已在 `本轮结论.md` 更正；正确为正常重启 `0xd8fa3879`（MEM_SR=1）、睡眠类 `0xd8da3879`（0）。
- **有效对照**：是（pmset 单变量），但属于不同睡眠路径，不是 S3 成功对照。
- **回退**：`pmset-restored.txt` 与 `pmset-before.txt` 完全一致（hibernatemode 3）。

### 2.7 `s3-exit-audit-20261105` — 低层交接链路离线审计

- **日期**：2026-11-05 深夜–11-06 02:18。
- **目的**：逐条核对 `IOPMrootDomain → sleepPlatform → handleSleepKernelCallback → AcpiEnterSleepState → AcpiHwLegacySleep` 与唤醒入口，判断 `0x1F` 的语义与下一步实验。
- **配置改动**：无（纯离线反汇编 + 只读查询）。
- **结果/贡献**：
  - 撤销“`0x1F` 早于 SLP_EN”的旧推断；`0x1F` 是 `kIOPMTracePointSystemSleep`，表示“最后一次进入睡眠点之后”。
  - 用键盘背光/EC 立即灭、无内核输出，支持“系统确实进入低功耗驻留，之后没正常醒回”。
  - 首次提出 15 s dark wake 边界：“5 s/8 s/15 s 能醒”都是 dark wake，**真实 S3 从未被成功唤醒**。
  - 用 01:54/02:01 两轮闹钟与 boot-lag 修正，指出 `ShutdownCause`/`Failure` 都是新内核启动后写的。
- **判定**：审计本身有效，但其 §11 的“fECSupportsDeepSleep=0 → S3 唤醒源未武装”推理链**已被 11-06 的 `审计修正与驻留时间` 推翻**；§10 的“真实断电 ≈ Entering+5–10 s”也被 17:25 秒表的 3.92 s 驻留模型取代。
- **有效对照**：不适用（无实验）。
- **回退**：不适用。

### 2.8 `s3-wake-arm-audit-20261106` — 唤醒源审计 + 短窗口 RTC + WDT + EC `_PRW`

- **日期**：2026-11-06 10:19–21:02（含 17:35、18:19、20:57 三次睡眠）。
- **目的**：修正前一轮的三处错误；测出 S3 驻留；在 S3 内安排 RTC 闹钟；用只读探针核对 WDT/CMOS；补 EC0 `_PRW` 测试 GPE 0x6E。
- **配置改动**（按时间）：
  1. 17:43 安装 CMOS 探针：`ASUSResetProbe` `44A781DD-BC2F-3A98-B79E-035FFEE60648`；boot-args 追加 `-asuswakearmcmos -asuswakearmawake`；config `33a06894…→58d7e747…`。
  2. 17:55 安装 WDT 探针：`ASUSResetProbe` `A8A764FB-16D1-39CB-BF35-5EA1DB91036A`；config 不变。
  3. 20:26 安装 `SSDT-EC-PRW.aml`（93 B）+ config `ACPI/Add`；config `58d7e747…→c2043e93…`；给 EC0 增加 `_PRW {0x6E, 0x03}`。
- **结果**：
  - **T+23 短窗口闹钟（17:35）**：闹钟 `17:35:58`，`Entering Sleep 17:35:50`，估计 S3 入口 `~17:35:56.2`、复位 `~17:36:00.1`；新内核 17:36:21.000295；boot `BA7C58DB…→896BFE48…`；`0x1F`。**没有唤醒。** 注意：S3 入口是“按上一轮 Entering+6.18 s”估算的，不是本轮 LED 观察。
  - **无闹钟 + WDT（18:19）**：boot `D6422C1D…→BA93A4F5…`；`GEN_PMCON_A` 睡前 `0xd8fa3879`、睡后 `0xd8da3879`；WDT 两次均 `EN=0 TOV=0 STS=0 raw=0x00002000`；`0x1F`。**PCH CWDT 假说排除。**
  - **EC0 `_PRW`（20:57）**：`ioreg` 确认 `EC0 acpi-wake-gpe=110`；`Entering DarkWake 20:57:18` → `Entering Sleep 20:57:32` → 新内核 `20:58:06`；boot `3C5D2E5C…→D8D4E813…`；`0x1F`；`0xd8da3879`；WDT `EN=0 TOV=59 timeout=60 STS=0`。**GPE 0x6E 不是充分条件。**
- **判定**：三处静态修正（FIX_RTC 语义、`fECSupportsDeepSleep` 不减少 GPE 武装、3.92 s 驻留）质量高；三次睡眠全部失败。WDT 排除成立；`_PRW` 排除“仅缺 0x6E 唤醒位”成立；RTC 闹钟是否武装仍未解决（CMOS AIE=0 的证据不足，见 §5）。
- **有效对照**：短窗口是单变量（闹钟时刻）；WDT 是“无闹钟”基线；`_PRW` 是单变量注入且 `ioreg` 确认生效。三者都是有效负对照。
- **回退**：**未回退**。`_PRW`、CMOS/WDT 探针、`-asuswakearmcmos/-awake` 仍在当前 EFI；这是当前残留之一。

### 2.9 `ec-sleep-skip-20261106` — AppleACPIEC vendor 写跳过 v1/v2/v3

- **日期**：2026-11-06 21:13–23:46（23:58 轮见下）。
- **目的**：跳过 `AppleACPIEC` 在睡眠路径写 EC `0x10/0x14/0x16/0x68/0x6C/0x70`，验证“EC 内部状态机因 macOS 写入不接受的值而在约 4 秒后断电”。
- **配置改动/迭代**：
  - v1 21:14：NootedGreen `A294E62F-83E8-3EE5-8779-01F21048E881`；config 追加 `-ngreenasusecskip`（`c2043e93…→bc4739b1…`）。v1 在 21:16:26 的 boot 中被加载过约 5 分钟，但**没有睡眠测试**；21:23 的测试用的是 21:19 安装的 v2-prologue（`4C02A576…`）。
  - v2-prologue 21:19：`4C02A576-D657-301F-90F2-C8F102723605`；只放宽 phase2 序言 4 字节 + 日志。
  - v2 full 21:33：`7ADF267A-A838-32B1-9393-6442987B9C51`；跳过 phase1+phase2 的 `0x10/0x14/0x16/0x68`。
  - v3 21:55：`8F881622-020B-3FAD-AAD6-555232CDE51A`；钩 `gatedHandleSystemStateTransition`，只跳过 `0x10/0x14/0x6C/0x70`。
- **结果**：
  - **21:23（v2-prologue）**：`21:23:58 Entering Sleep ... 0 secs`，同一秒 `DarkWake from Invalid [CDNP] : due to /HID Activity 1 secs`；boot UUID 不变；**没有正式 Sleep→Wake 记录**（pmset 后来把它计为 1 次 0 秒 dark wake）。**这是睡眠在 dark wake 阶段被 HID 取消，不是 S3。**
  - **21:37（v2 full）**：`21:37:28 Entering Sleep` → `21:38:23 cause 5` → `21:38:24 0x1F`；boot `8758E4B5…→5F7B3BCA…`；`0xd8da3879`；`before.txt` 的 WDT 为 `EN=0 TOV=59 timeout=60 STS=0 raw=0x203B`（判读文档写 `TOV=0`，与 `before.txt` 不一致）；无 `skip-count`（复位后 IORegistry 丢失，不能证明钩子是否执行）。
  - **22:00/22:02（v3）**：两次都是 `darkwakelinger` 创建后 **约 2.3 s / 6 s** 出现 `Keyboard eventType:3 -> UserIsActive`，随后 `SystemHasPoweredOn`；`pmset` **没有 `Entering Sleep`**，`Total Sleep/Wakes=0`，boot UUID `0F18BC34…` 不变。**不是“真的进了 S3”，是键盘在 dark wake 窗口内取消了睡眠。**
  - **22:19（hibernate-off）**：`hibernatemode 0 / standby 0`、`/var/vm` 空；`22:19:31 Entering Sleep` → `22:20:30 cause 5` → `22:20:31 0x1F`；新 boot `69926ED9…`；`0xd8da3879`；无 panic。
  - **23:58（总结提到、工作区无独立文档）**：当前 `pmset` 日志可核对：`23:57:55 darkwakelinger` → `23:58:10 Entering Sleep` → 新 boot `2026-11-07 00:00:15`（`A724CC88…`）→ `00:00:39 cause 5` → `00:00:41 0x1F`；`Total Sleep/Wakes=0`。`Entering→新内核` 为 125 s，**不支持 4 秒模型**（更像关机后手动开机）。
- **判定**：v1/v2/v3 都没有真正改变 EC 睡眠写：v1 已加载但没有睡眠测试；v2 钩错/未执行；v3 无 `skip-count`，据 `CommandCount=2` 推断因 `0x173 bit0=0` 永不派发，**inert**。21:23 与 22:00/22:02 的“未复位”是取消睡眠，不是 S3 成功；hibernate-off 不修复；23:58 是重复基线失败。EC vendor 写方向可以结案（**但只能结案“这些钩子没生效”，不能结案“macOS 不写”**）。
- **有效对照**：v2 full 是单变量负对照（但钩子执行未证）；v3 不是有效对照（inert）；HID 两轮不是 S3 对照；hibernate-off 是单变量负对照。
- **回退**：**未回退**。v3 `8F881622…` 仍加载；`-ngreenasusecskip` 仍在 boot-args；`hibernatemode 0/standby 0` 与空 `/var/vm` 仍保持。基线 kext 备份在 `install-20261106-211438/NootedGreen.kext.before`（`2CF51524…`）。

### 2.10 `linux-ec-对照` — Linux 同机 EC dump / deep S3 对照

- **日期**：2026-11-04 20:00–11-05 16:42。
- **目的**：在 Linux 成功 deep S3 前后 dump 同一 EC 窗口（0xFE0D0000，192 KiB）和标准 EC io，找“Linux 写了而 macOS 没写”的 EC 睡眠交互。
- **配置改动**：macOS 无；Linux 侧只读脚本（`ec_sys write_support=0`、`dd if=/dev/mem`）。
- **结果**：
  - Linux 清醒 dump `ec-dump-20261104-122229Z`（196,608 B，dd 成功）；成功睡后 dump `14:24`；两轮重复 before/after `15:36/15:39/15:44/15:46`。
  - 首轮候选：ECW2+0x3A `0x02→0x03`（3 例），ECW1+0x0D `0x00→0x05`；随后 `0x0D` 因四份值各不相同被证伪；`0x3A` 又因与 uptime 同步被降级。
  - 11-05 凌晨的“同启动内 io 对照”提出 `+0xE9 0x02→0x03`、`+0xC5 0x20→0x80`、`+0xE8/+0xFA` 变化；随后 deep S3 跟踪又看到 `0xE9 0x03→0x00`、`_WAK` 前主机向 CD58 提交 `0xE7`，**再次撤回“0x03=成功睡眠标志”**。
  - Linux deep S3（`ec-sleep-observe-20261104-173414Z`）：`t-before=1793813654`、`t-after=1793813688`（约 34 s）；`dmesg-after` 有 `suspend entry (deep)`、`ACPI: EC: EC stopped`、`Low-level resume complete`、`EC started`、`suspend exit`；`mem_sleep-after=[deep]`。
  - 11-05 deep 跟踪（`deep-S3跟踪结论-20261105.md`）：原始目录 `~/Downloads/asus-ec-trace-20261105-055340Z---deep-sleep/`；boot ID 不变；`suspend_stats` success 0→1；161/161 trace；`sleep_returned rc=0`；睡前 0 次 ECW 写请求，77 次全在 `machine_suspend` 返回后。
- **判定**：Linux S3 正常是**强平台对照**；但**没有找到 Linux 特有的睡前 EC 命令**。CD58/0xE9 的“睡眠标志”说被两次撤回，不能作为 macOS 缺握手的证据。EC 写方向不应再基于这些字节推进。
- **有效对照**：Linux deep S3 成功（平台能力对照）；不是 macOS 变量的对照。
- **回退**：不适用。

### 2.11 `linux-pmio-20261106` — Linux 睡前 PMIO/EC 写序列

- **日期**：2026-11-06 18:22–20:25。
- **目的**：抓 Linux deep S3 前对 PM1/GPE0/SMI/WDT/EC 端口的最后写入，与 macOS 静态 `_PTS`/LPTS 对比，找具名缺失写。
- **配置改动**：macOS 无；Linux 侧 `asus-pmio-sleep.sh` 只读 + 一次 deep S3（用户确认 `YES`）。
- **结果**：采集 `asus-ec-trace-20261106-121437Z---deep-sleep.tar`，`capture_exit=0`、`cleanup_failed=0`、deep S3 进入并成功返回、boot_id 不变。
  - `PM1_STS 0x1800`：`0x0000→0x0001`
  - `PM1_EN 0x1802`：`0x0020→0x0100`（睡前无 RTC_EN/PWRBTN_EN，唤醒后 PWRBTN_EN）
  - `PM1_CNT 0x1804`：`0x1401→0x3401`（SLP_TYP=5、SLP_EN，匹配 `_S3={5,0,0,0}`）
  - `SMI_EN 0x1830`：`0x33→0x23`；`SMI_STS 0x1834=0x10`
  - `GPE0_EN 0x187C–0x187E`：**`0x46 / 0x62 / 0x0C`**；`0x62` 含 **GPE 0x6E（EC）**
  - WDT `0x1854=0x0000203B`：`EN=0 TOV=59 timeout=60 STS=0`
  - EC：睡前/睡后 10 字节变化（`0xC5 0x20→0x80`、`0xE8 0xDF→0xFE`、`0xFA 0x2A→0x49`），`0xE9` 本次保持 `0x02`；CD58 `0x02→0xE7`，`_WAK` 命令残留，不是稳定睡眠标志。
- **判定**：Linux 的最终 GPE0_EN 确实包含 0x6E，macOS 不包含；据此提出 `_PRW` 候选。**但 20:57 的 `_PRW` 实测失败，说明“只缺 0x6E”不是根因**；该文档 §3 的因果解释（EC 等不到 0x6E → 4 秒断电）已被自己的后续实验否定。RTC_EN 在 Linux 睡前也没有置位，说明“RTC_EN 未置”不是复位必要条件。
- **有效对照**：Linux deep S3 成功 + 终点掩码，是有效平台对照。
- **回退**：不适用。

### 2.12 `linux-ec-trace-kit-20261105` — Linux 采集包部署

- **日期**：2026-11-05 12:28–12:30。
- **目的**：把只读的 Linux 跟踪资格/采集脚本放到 UMaster `/ASUS-EC-TRACE-20261105/`，先确认内核能力，不睡眠。
- **配置改动**：只复制文件到 OC 分区；**未改 EFI/OC 配置**。
- **结果**：5 个文件，SHA256SUMS 校验通过，`bash -n` 通过；部署收据 `runtime_tested_on_Linux=false`；工作区没有该包在 Linux 的实际结果。
- **判定**：**工具交付，不是实验**；后来被 `linux-pmio-20261106` 的自包含脚本取代。不能作为证据。
- **有效对照**：不适用。
- **回退**：不适用（USB 上文件保留，EFI 未动）。

### 2.13 `install-probe-v3-20261104` — 只读 ASUSResetProbe 安装史

- **日期**：2026-11-04 15:21–18:56。
- **目的**：安装只读 PMC/EC 探针，取得睡眠失败后的 GEN_PMCON 与 EC RAM。
- **配置改动**：`ASUSResetProbe.kext` 多版本；boot-args 追加 `-asusresetprobe`；config `56e8ee44…→321e4e33…→33a06894…`。
- **结果**：
  - v3.0 安装（11-04 下午，收据文件 16:39）。
  - v3.1：`-asusresetprobe` 启动时在 kext start 阶段 panic（backtrace 仅 `org.asus.sleep.ResetProbe`），原因是早期上下文映射 128/192 KiB；用户自行去掉参数恢复。
  - v3.2：因未声明 `IOPCIFamily` 依赖，内核拒绝加载（无 `loaded` 标记）。
  - v3.3（`E26935E1-23B3-312D-A856-350AD4B9DEA7`）：18:28 首次成功，PMBS=0x1800、PWRM(GNVS)=0xFE000000、`GEN_PMCON_A=0xd8fa3879`、EC 192 KiB dump 成功（53 个非 0/FF 字节集中在 +0x380..+0x3E7）。
  - 18:37 睡眠重启后：`GEN_PMCON_A=0xd8da3879`（与正常重启只差 bit21）；EC RAM diff 仅 8 字节电池/温度/风扇遥测。
- **判定**：探针资格最终成立，是后续所有 manifest 的基础；**不是睡眠修复**。文档末尾“bit21 睡眠=1、正常=0”方向写反，后被 `hib25` 更正。`asus-reset-pch-mmio` 从未成功发布。
- **有效对照**：正常重启 vs 睡眠失败的 PMC 对照是有效测量对照。
- **回退**：未回退；v3.3 常驻，后来被 11-06 的 CMOS/WDT 版本替换。

### 2.14 `install-20261104-113937` / `install-v2-20261104-123907` — 两个仅 config 备份目录

- **日期**：2026-11-04 11:39 / 12:39。
- **目的**：从文件名与相邻收据推断，是 ASUSResetProbe v2 安装前的 config 备份（尚未加入 `ASUSResetProbe.kext` 条目）。
- **配置改动**：无实验改动；两份文件 **SHA256 完全相同**（`3c09df02…`），boot-args 均不含 `-asusresetprobe`；`Kernel/Add` 均无 `ASUSResetProbe.kext`。
- **结果**：没有收据、没有启动/睡眠记录。
- **判定**：**安装备份，不是实验**；两份重复。不能用于任何判读。
- **有效对照**：不适用。
- **回退**：不适用。

### 2.15 根级 md / 会话转录

- **`EC复位原因只读可行性.md`（11-04 11:23）**：确认 `0xFE0D0000` EC RAM 与 PCH 保留 MMIO 可只读；`H_EC` 是 `_STA=0` 的空桩，`EC0` 才是真 EC；结论“通道存在、偏移待定位”。**仍有效**，是探针设计的依据；不是实验。
- **`复位原因寄存器定位.md`（11-04 11:27）**：GEN_PMCON_A/B = PWRM+0x1020/0x1024，有 Intel EDC 与 DSDT 依据；**但 §2 的位表（bit1 SUS_PWR_FLR、bit2 PWR_FLR、bit3 PWR_FLR_RST、bit4 GEN_RST_STS）是错的**，后来修正为 bit9 HOST_RST_STS、bit14 PWR_FLR、bit16 SUS_PWR_FLR、bit21 MEM_SR、bit24 GBL_RST_STS。旧 manifest 的“PWR_FLR_RST/GEN_RST_STS=true”标签就是错误位表留下的。
- **`KDP传输资格深挖结论.md`（11-04 11:17）**：190 个 kext 全查，`IOSkywalkNetworkKDPPoller` 是抽象类，无具体后端；USB 网卡无法在内核停机上下文轮询；**KDP 路线不可行**，结论仍成立。**但文中“`0x1F` 是 EC/BIOS 在非正常复位时写的标准标记”是错的**：它是内核 `kIOPMTracePointSystemSleep`，不是 EC/BIOS 写的。
- **`会话-制定现场取证推进方案-提取.txt`（11-04 11:09）**：2026-11-03 Codex 会话转录，含 KDP/GGTT/V71 历史；结尾多个 agent 因额度失败，**没有可用的新结论**；仅作背景，不应作为证据引用。

### 2.16 `src/probe/dumps/manifest-*.json`

见 §3。

---

## 3. `manifest-*.json` 时间线与字段

### 3.1 字段表

| # | 采集时间 | 该 boot 时间 | `GEN_PMCON_A` | bit21 MEM_SR | WDT raw / EN / TOV / timeout | CMOS AIE / SET | 场景 | 证据路径 |
|---:|---|---|---|---:|---|---|---|---|
| 1 | 2026-11-04 16:20:39 | 16:17:30 | — | — | — | — | 探针未工作（无窗口、`pmcon=null`） | `src/probe/dumps/manifest-20261104-162039.json` |
| 2 | 2026-11-04 16:31:32 | 16:29:00 | — | — | — | — | 同上（v3.1 前后） | `...-163132.json` |
| 3 | 2026-11-04 18:12:17 | 18:08:30 | — | — | — | — | 同上（v3.2 未加载） | `...-181217.json` |
| 4 | 2026-11-04 18:37:09 | 18:35:06 | `0xd8da3879` | 0 | — | — | **首次睡眠失败后 dump**（普通重启基线为 `0xd8fa3879`） | `...-183709.json` |
| 5 | 2026-11-04 19:38:15 | 18:35:06 | `0xd8da3879` | 0 | — | — | 同一 boot 的重复快照 | `...-193815.json` |
| 6 | 2026-11-04 19:38:23 | 18:35:06 | `0xd8da3879` | 0 | — | — | 同一 boot 的重复快照 | `...-193823.json` |
| 7 | 2026-11-04 19:43:16 | 19:40:15 | `0xd8da3879` | 0 | — | — | **hib25 失败后**（hibernatemode 25） | `...-194316.json` |
| 8 | 2026-11-05 01:45:21 | 01:43:21 | `0xd8da3879` | 0 | — | — | 凌晨睡眠失败后 | `...-20261105-014521.json` |
| 9 | 2026-11-05 11:25:53 | 11:21:51 | `0xd8fa3879` | 1 | — | — | v1 普通启动（正常） | `work/ec-deepsleep-20261105/ordinary-boot-probe/...` |
| 10 | 2026-11-05 11:35:22 | 11:32:05 | `0xd8fa3879` | 1 | — | — | v2 普通启动（正常） | `work/ec-deepsleep-v2-20261105/ordinary-boot-probe/...` |
| 11 | 2026-11-05 12:16:37 | 12:13:00 | `0xd8da3879` | 0 | — | — | v2 第二次测试前的 boot（`after-sleep-1-probe`；第一次失败与本次之间用户确认有其他启动/系统切换） | `work/ec-deepsleep-v2.../after-sleep-1-probe/...` |
| 12 | 2026-11-05 12:24:17 | 12:20:37 | `0xd8da3879` | 0 | — | — | **v2 第二次失败后** | `.../after-sleep-2-probe/...` |
| 13 | 2026-11-05 16:16:43 | 16:14:08 | `0xd8da3879` | 0 | — | — | **v71 quiet 失败后** | `work/v71-quiet-mmio.../after-sleep-probe/...` |
| 14 | 2026-11-05 16:41:46 | 16:36:49 | `0xd8da3879` | 0 | — | — | **cache-flush 失败后** | `work/s3-cache-flush.../after-sleep-probe/...` |
| 15 | 2026-11-05 18:55:46 | 18:53:40 | `0xd8da3879` | 0 | — | — | 外置介质清场睡眠失败后 | `src/probe/dumps/manifest-20261105-185546.json` |
| 16 | 2026-11-06 18:21:19 | 18:19:01 | `0xd8da3879` | 0 | `0x2000 / 0 / 0 / 1` | 5 s: `0 / 0` | **WDT 测试失败后**；manifest **JSON 截断** | `work/s3-wake-arm.../wdt-sleep-test.../ec-dump/...` |
| 17 | 2026-11-06 18:21:39 | 18:19:01 | `0xd8da3879` | 0 | `0x2000 / 0 / 0 / 1` | 5 s: `0 / 0` | 同一 boot 的第二次快照 | `.../ec-dump2/...` |
| 18 | 2026-11-06 23:44:19 | 23:23:11 | `0xd8da3879` | 0 | 5 s & 180 s: `0x2000 / 0 / 0 / 1` | 5 s & 180 s: `0 / 0` | 22:19 失败后的 boot；含唯一一份完整 180 s CMOS | `src/probe/dumps/manifest-20261106-234419.json` |
| 19 | 当前 boot（00:00:15 起） | 2026-11-07 00:00:15 | `0xd8da3879`（ioreg） | 0 | 5 s & 180 s: `0x2000 / 0 / 0 / 1` | 5 s & 180 s: `0 / 0` | 23:58 失败后的 boot；无落盘 manifest | 当前 `ioreg`；`pmset -g log` |

### 3.2 读数解释与限制

1. **`0xd8fa3879` vs `0xd8da3879` 的 XOR 是 `0x00200000`（bit21）**；前者出现在“干净普通重启”boot（#9、#10），后者出现在所有睡眠失败后 boot（#4–#8、#11–#19）。这是目前最稳定的经验标记。
2. **但 bit21 的语义没有被本机验证**。文档按 coreboot Alder Lake 命名它为 `MEM_SR`，并据此说“睡眠=0 → 冷复位/断电”；同时 manifest 又显示 `PWR_FLR=0`、`SUS_PWR_FLR=0`、`HOST_RST_STS=0`、`GBL_RST_STS=0`。**“冷复位/断电”与“没有任何电源失败位”在文档内部是冲突的**：如果真是断电/冷复位，至少应讨论为什么电源失败位全 0；如果位全 0 表示电源没丢，就不能把 `MEM_SR=0` 单独解释成“断电”。
3. **`0xd8da3879` 会跨 boot 残留**：`ec-prw` 睡前（20:56，boot 20:54:31）已经是 `0xd8da`，说明它不一定只表示“本次 boot 由睡眠失败产生”，也可能继承上一次失败。因此“睡前读数=正常基线”的假设并不总成立；审计时应以“同一次 boot 内是否有干净重启”区分。
4. **WDT**：所有可读样本 `EN=0`、`STS=0`；`TOV=0/timeout=1`（raw `0x2000`）与 `TOV=59/timeout=60`（raw `0x203B`）只是 timeout 字段/探针版本差异，**不能读成看门狗被武装**。`0x203B` 出现在 20:56、21:23、21:36 的 `before.txt`，`0x2000` 出现在 18:21、23:44 与当前；两者都 `EN=0`。
5. **CMOS**：只有 5 s/180 s 快照，`AIE=0`、`SET=0`、`StatusB=2`；但 `alarm_decoded.day=80` 是非法 BCD，且 `alarm` 值在不同 boot 间不稳定（23:44 为 `-2146154191`，当前为 `18446744071563589400`），说明**闹钟寄存器的解析/快照并不可靠**。更重要的是：**没有一份“刚执行 `pmset schedule wake` 后的 180 s 快照”**；18:21 的 manifest 只有 5 s，且文件被截断。因此“`pmset` 不写 CMOS/AIE=0”只能算弱证据。
6. **`asus-reset-pch-mmio` 在所有 manifest 中都不存在**，只有 `asus-reset-ec-ram` 与经 GNVS `PWRM` 读到的 PMC。任何“PCH MMIO 直读”结论都缺证据。

---

## 4. 总表

| 实验 / 目录 | 日期 | 单一变量 / 目的 | 结果 | 结论 | 有效对照 | 回退 |
|---|---|---|---|---|---|---|
| `ec-deepsleep-20261105` | 11-05 | `fECSupportsDeepSleep` 阈值 3→1（v1） | 普通启动通过；无 patch 日志；**未睡眠** | 未验证，不构成实验 | 否 | 被 v2 取代；boot-arg 12:25 移除 |
| `ec-deepsleep-v2-20261105` | 11-05 | 同一阈值补丁 v2 + 正确符号索引 | 2 次失败；第二次关机；`0x1F`；`CD58=0`；`0xd8da` | 未修复；补丁执行边界未证 | 部分（第二次受控） | boot-arg 移除，kext 保留 |
| `v71-quiet-mmio-20261105` | 11-05 | 诊断 MMIO 读 quiet 化 | 失败；`0x1F`；`0xd8da` | 该诊断读非必要，非根因 | 是 | EFI 已恢复 |
| `s3-cache-flush-20261105` | 11-05 | 末次 PM1 写前 WBINVD | 失败；`0x1F`；`0xd8da` | 候选未修好；thunk 执行未证 | 是 | EFI 已恢复 |
| `watchdog0-对照-20261105` | 11-05 | `watchdog=0` | 失败；cause 5；`0x1F` | VirtualSMC 看门狗证伪 | 是 | 已回退到 `33a06894` |
| `hib25-对照-20261104` | 11-04 | `hibernatemode 25` | 失败；`0xd8da` | 休眠路径也失败；共同段 | 是（不同路径） | pmset 回到 3 |
| `s3-exit-audit-20261105` | 11-05/06 | 离线睡眠链审计 | 撤销“1F 早于 SLP_EN”；提出 15 s dark wake 边界 | 审计有效；部分结论后被推翻 | 不适用 | 不适用 |
| `s3-wake-arm-audit-20261106` | 11-06 | 三处修正 + T+23 闹钟 + WDT + `_PRW` | 三次均失败；WDT 排除；GPE 0x6E 不充分 | 唤醒源方向未修好；`_PRW` 不是充分条件 | 是（3 个负对照） | **未回退**（`_PRW`/探针仍在） |
| `ec-sleep-skip-20261106` | 11-06 | 跳过 EC vendor 写 v1/v2/v3 | v3 inert；v2 失败；HID 轮是取消睡眠；hibernate-off 失败；23:58 失败 | EC 钩子未生效；EC 写方向未能证明 | v2/ hiber-off 部分；v3 否 | **未回退**（v3 + boot-arg + pmset 0/0） |
| `linux-ec-对照` | 11-04/05 | Linux EC dump / deep S3 | Linux S3 多次成功；无可复现睡前 EC 命令 | 平台对照成立；CD58/0xE9 说法撤回 | 是（平台） | 不适用 |
| `linux-pmio-20261106` | 11-06 | Linux PMIO/EC 睡前写 | Linux S3 成功；GPE0_EN `46/62/0C` 含 0x6E；WDT 未武装 | 0x6E 差异真实，但不是充分根因 | 是（平台） | 不适用 |
| `linux-ec-trace-kit-20261105` | 11-05 | Linux 采集包部署 | 仅部署；`runtime_tested_on_Linux=false` | 工具，不是实验 | 不适用 | 不适用 |
| `install-probe-v3-20261104` | 11-04 | 只读 PMC/EC 探针 | v3.1 panic、v3.2 未加载、v3.3 成功；首个失败 dump | 探针资格成立，非修复 | 是（PMC 测量） | 未回退（后被替换） |
| `install-20261104-113937` | 11-04 | config 备份 | 无记录 | 安装备份，不是实验 | 不适用 | 不适用 |
| `install-v2-20261104-123907` | 11-04 | 同上 | 与上一项字节相同 | 重复备份 | 不适用 | 不适用 |
| 根级 3 个 md + 会话转录 | 11-04 | 可行性/定位/KDP/历史 | 部分结论仍有效；含两处旧错 | 背景材料，不是实验 | 不适用 | 不适用 |

---

## 5. 与 `reference/睡眠问题现状总结-20261107.md` 对照

### 5.1 矛盾

| # | 最新总结的说法 | `work/` 中的证据 | 审计判断 |
|---:|---|---|---|
| 1 | §1/§2：S3 驻留 **3.92 s**，并把它当作所有轮次的统一模型 | 3.92 s 只有 17:25 一轮 LED 秒表；其余 `Entering→新内核` 为 30–36 s（v71、cache-flush、17:35、20:57）、60 s（21:37、22:19）、97 s（v2 第二轮 12:19→12:20:37）、125 s（23:58→00:00:15） | **过度泛化**。3.92 s 是“有 LED 观察的一轮”的结论，不是所有轮次的硬常数；v2 第二轮与 23:58 更像“关机后手动开机” |
| 2 | §2：HID 在线时“1–2 秒被唤醒 → 还没到 4 秒故障点 → 存活” | 21:23 是 `Entering Sleep 0 secs` + 同一秒 `DarkWake ... HID Activity 1 secs`；22:00/22:02 是 `darkwakelinger` 创建后约 2.3 s/6 s 键盘事件，**根本没有 `Entering Sleep`** | **机制说法不准确**：不是“进了 S3 但在 4 秒前醒”，而是**睡眠在 15 s dark wake 窗口内被取消**。结论（不是 S3 成功）仍成立 |
| 3 | §3：EC 睡眠 vendor 写“macOS 根本不写” | v3 只能证明 `gatedHandleSystemStateTransition` 从未被调用（无 `skip-count`；文档据 `CommandCount=2` 推断 `0x173 bit0=0` 提前返回）。`prepareForSystemSleepPhase1/2` 是另一条路径，是否执行**没有运行时证据**；v1/v2 钩子也没有 skip-count | **过强**。应改为“v3 路径不执行；phase1/2 未证；没有观察到生效的 EC 写跳过” |
| 4 | §3：`SMC shutdown cause 5` 作为故障特征 | `v71/after-sleep-power.txt` 中 11-05 11:22、11:32、12:57、13:13、13:58、14:51、15:54、16:10 等**普通重启**也记录 cause 5 | cause 5 = “软件发起关机”，**不特异**；只有与 `Failure 0x1F` + boot UUID 变化组合才有意义 |
| 5 | §3：hibernation/standby “22:19、23:58 两轮仍复位” | 22:19 有独立文档；**23:58 没有工作区文档**，只能从当前 `pmset` 日志与当前 boot 反推；且 23:58 时 hibernate 已经是 0，它不是“hibernation 变量”轮，而是重复基线 | 表述混淆；23:58 应单列为“无新变量复测”，并补证据 |
| 6 | §3：RTC `AIE=0, SET=0`，据此排除闹钟 | 只有 5 s/180 s 快照；18:21 的 180 s 数据缺失且 manifest 截断；23:44 与当前的 alarm 解码 `day=80` 非法、alarm 值在不同 boot 间不稳定 | **证据不足**。AIE=0 可以记录，但不能据此断言“pmset 从不写 CMOS”，因为没有“刚 schedule 完”的 180 s 快照 |
| 7 | §4.2：`0x1F` 表示平台没走正常 resume | 与 `s3-exit-audit` 的“after last point of entry to sleep”一致 | 一致；但根目录 `KDP传输资格深挖结论.md` 仍写“EC/BIOS 写的标准标记”，**旧文档未同步** |
| 8 | §7：当前 NootedGreen v3、pmset 0/0、EC0 110、boot-args | 本次只读核对全部一致（另：config SHA256 `bc4739b1…`；当前 `GEN_PMCON_A=0xd8da`；`GPE0_EN=46/40/04`） | 基本一致；总结未列 config 哈希与当前 GPE 掩码 |

### 5.2 遗漏（最新总结没有覆盖，但 `work/` 有实验/证据）

1. **`s3-cache-flush-20261105`（末次 PM1 写前 WBINVD）**：完整构建、安装、applied、睡眠失败、回退。总结全文未提。
2. **`v71-quiet-mmio-20261105`（诊断 MMIO quiet）**：完整单变量实验、失败、恢复。总结未提。
3. **`ec-deepsleep-20261105` / `-v2`（`fECSupportsDeepSleep` 阈值 3→1）**：v2 有两次真实睡眠（第二次关机），总结只提“v1/v2/v3 钩子”时实际在说 `ec-sleep-skip`，没有单列这组 `AppleACPIPlatform` 补丁实验。
4. **`watchdog0-对照`（VirtualSMC `watchdog=0`）**：总结只列“PCH 看门狗 CWDT”，没有列 SMC 看门狗对照（虽然结论同为排除）。
5. **外置介质清场（ExternalMedia=0，18:53 仍失败）**：只在 `watchdog0/操作与判定.md` 中，总结未列。
6. **T+23 短窗口 RTC 闹钟（17:35）**：失败；总结的 RTC 行只写 AIE=0，没有写这次“按估算闹钟落在 S3 内仍未醒”的关键负结果。
7. **21:23 / 22:00 / 22:02 三次“取消睡眠”**：总结只用一句“HID 在线 1–2 秒存活”概括，未标明它们不是 S3、也没有正式 Sleep→Wake 记录（21:23 后来被计为一次 0 秒 dark wake，22:00/22:02 连 `Entering Sleep` 都没有）。
8. **23:58 轮的证据**：工作区没有独立目录/文档；总结引用了它，但没有给路径。当前 `pmset` 日志与 `ioreg` 可补，但应落盘。
9. **Linux s2idle 的证据路径**：总结 §1 说“s2idle 和 deep S3 都正常”；`work/` 只有 deep S3 的明确记录（`ec-sleep-observe-20261104-173414Z`、`deep-S3跟踪`、`linux-pmio`）。s2idle 成功样本不在 `work/`，应补路径或降级表述。
10. **探针安装史中的两次失败**（v3.1 start panic、v3.2 未加载）：总结未提；这影响“manifest 为什么有些为空”的判读。
11. **`asus-reset-pch-mmio` 始终缺失**：总结未提这一证据限制。
12. **18:21 manifest 截断 / 180 s 数据缺失**：总结未提；直接影响 AIE 结论。

### 5.3 重复实验

1. **`install-20261104-113937` 与 `install-v2-20261104-123907` 字节完全相同**（`3c09df02…`，40,057 B），都是无文档的 config 备份；属于重复存档。
2. **18:19 的 WDT 睡眠测试** 除了“读 WDT”外没有新的睡眠行为变量（无闹钟、无 `_PRW`；只换了只读 WDT 探针），本质上是对 17:25 基线的重复；它只贡献了“WDT EN=0/STS=0”这一读数。
3. **23:58 轮**在 22:19 已关闭 hibernate/standby 之后没有新增变量，是重复基线失败；这违反总结 §8 D“没有新增观测量时不再反复睡眠试错”的自定规则。
4. **`s3-exit-audit` 与 `s3-wake-arm-audit` 高度重叠**：后者用三节专门修正前者（FIX_RTC、`fECSupportsDeepSleep`、驻留时间）。这是“同一链路重复审计”，不是独立实验；引用时应以 11-06 修正版为准。
5. **`linux-ec-trace-kit-20261105` 的脚本在 `linux-ec-对照` 与 `linux-pmio-20261106` 中各有一份**（`asus-ec-trace-qualify.sh` 3,659 B、`asus-ec-trace.sh` 6,638 B），属于复制而非新实验。
6. **EC vendor 写钩子 v1/v2/v3（含 v2 两次构建）**：同一假设的 4 个构建；其中 v1 虽在 21:16 的 boot 中加载，但**没有睡眠测试**；v2-prologue 与 v2-full 是同一轮的两次尝试。应在总结中合并为“一次失败方向”，避免读者以为是 4 个独立实验。

### 5.4 其他证据质量问题（不属于“矛盾”，但影响结论强度）

- **3.92 s 只有一轮 LED 秒表**；“LED 灭 = S3 入口”本身是假设（电源灯可能由 EC 控制，早于/晚于 SLP_EN）。
- **`pmset` 日志里的 `ShutdownCause`/`Failure` 都是新 boot 后写入**；不能用它们的时间戳减 `Entering Sleep` 得到驻留时间。总结已修正这一点，但 `watchdog0` 文档仍保留旧算法。
- **`0x1F` 的语义在根目录旧文档中仍是错的**（KDP 文档）；引用时应统一到 `s3-exit-audit` 的“after last point of entry”。
- **`GEN_PMCON_A` 位表旧错**：`复位原因寄存器定位.md` §2 与 11-04/11-05 早期 manifest 的标签不可用；只能用 raw 值。
- **当前 `pmset` 历史中，除 21:23 取消睡眠被计为 1 次（`Sleep/Wakes=1`，同时 `Dark Wake Count=1`）外，其余 `Sleep/Wakes since boot` 都是 `0`**；两份保存的 pmset 日志（v71、cache-flush）共 384 条记录全部为 `Sleep/Wakes=0`、`Dark Wake Count=0`。这与“macOS 从未完成一次真正的 Sleep→Wake”一致。

---

## 6. 特别确认：是否存在真正成功进入并正常恢复的 S3？

### 6.1 macOS：**没有任何一次**

判定标准（三者同时满足）：

1. `pmset` 出现 `Entering Sleep`，且之后出现对应的完整 `Wake`（不是 0 秒 dark wake 取消），`Total Sleep/Wakes` 增加的是完整睡眠；
2. boot UUID 不变；
3. 桌面/日常功能可用。

`work/` 中所有“boot UUID 不变”的记录都不满足第 1 条：

- **21:23 轮**：`21:23:58 Entering Sleep ... 0 secs`，同一秒 `DarkWake from Invalid [CDNP] : due to /HID Activity 1 secs`；没有完整 Sleep→Wake（后来 pmset 把它计为 1 次 0 秒 dark wake）。→ 睡眠被取消。
- **22:00/22:02 轮**：只有 `darkwakelinger`，随后 `Keyboard eventType:3 -> UserIsActive` / `SystemHasPowerOn`；**没有 `Entering Sleep`**；`Total Sleep/Wakes :0`。→ 睡眠在 dark wake 窗口被键盘取消。
- **所有失败轮**：boot UUID 改变 + `Failure 0x1F` + `cause 5`；不满足 1/2。
- **23:58 轮**：boot UUID 改变（`A724CC88…`），`00:00:41 Failure 0x1F`；不满足。

证据路径：
- `work/ec-sleep-skip-20261106/sleep-test-20261106/结果与判读.md`
- `work/ec-sleep-skip-20261106/sleep-test-v3-20261106/结果与判读.md`
- 当前 `pmset -g log`（21:23、22:00、22:02、23:58 段）
- `work/v71-quiet-mmio-20261105/after-sleep-power.txt`（含 11-05 全天 pmset 记录）
- `work/s3-cache-flush-20261105/after-sleep-power.raw`

**macOS 睡眠动作清单（按时间）**

| # | 时间（Asia/Shanghai） | 配置/变量 | 结果 | boot UUID 前→后 | 证据 |
|---:|---|---|---|---|---|
| 1 | 11-04 约 18:34 | 基线（hibernate 3） | `0x1F`；`0xd8da` | 未知 → 18:35:06 的 boot | `manifest-20261104-183709.json`、`install-probe-v3/安装收据.md` |
| 2 | 11-04 约 19:38 | `hibernatemode 25` | `0x1F`；`0xd8da` | 18:35:06 → 19:40:15 | `hib25-对照/本轮结论.md`、`manifest-20261104-194316.json` |
| 3 | 11-05 01:54:56 | 基线 + RTC 闹钟 `01:55:00` | 未醒；复位 | → `7C259F72…` | `s3-exit-audit/低层交接链路审计-20261105.md` §10 |
| 4 | 11-05 02:01:28 | 基线 + RTC 闹钟 `02:01:30` | 未醒；复位 | → `5B837F7D…` | 同上 |
| 5 | 11-05 11:41:03 | EC deepSleep v2 | `0x1F`；数据混淆 | `201AC5CD…` → 未记录 | `ec-deepsleep-v2/sleep-test-1.json` |
| 6 | 11-05 12:18:43 | EC deepSleep v2（受控） | 关机；`0x1F`；`CD58=0` | `1C04A27C…→A43226B4…` | `sleep-test-2.json`、`manifest-20261105-122417.json` |
| 7 | 11-05 16:13:35 | v71 quiet | `0x1F`；`0xd8da` | `292739C8…→F3188DFB…` | `v71/sleep-result.json`、`manifest-20261105-161643.json` |
| 8 | 11-05 16:36:13 | cache-flush WBINVD | `0x1F`；`0xd8da` | `317A9A03…→A37255B9…` | `s3-cache-flush/sleep-result.json`、`manifest-20261105-164146.json` |
| 9 | 11-05 17:56:06 | `watchdog=0` | cause 5；`0x1F` | 未记录 | `watchdog0/操作与判定.md` |
| 10 | 11-05 18:53:05 | 外置介质 `ExternalMedia=0` | cause 5；`0x1F`；`0xd8da` | → 18:53:40 的 boot | `watchdog0/操作与判定.md`、`manifest-20261105-185546.json` |
| 11 | 11-06 17:25:15 | 基线（LED 秒表） | S3 3.92 s 后复位 | → 17:26:00 | `s3-wake-arm/审计修正…` §3.3、当前 pmset |
| 12 | 11-06 17:35:35 | RTC 闹钟 T+23 | 未醒；复位 | `BA7C58DB…→896BFE48…` | `short-window/结果与判读.md` |
| 13 | 11-06 18:19 | 无闹钟 + WDT 探针 | `0x1F`；WDT 未武装 | `D6422C1D…→BA93A4F5…` | `wdt-sleep-test/结果与判读.md` |
| 14 | 11-06 20:57:18 | EC0 `_PRW` 0x6E | `0x1F`；`0xd8da` | `3C5D2E5C…→D8D4E813…` | `ec-prw-sleep-test/结果与判读.md` |
| 15 | 11-06 21:23:58 | v2-prologue | 取消（0 秒 dark wake） | `EB7136D9…` 不变 | `sleep-test-20261106/结果与判读.md`、pmset |
| 16 | 11-06 21:37:28 | v2 full | cause 5；`0x1F` | `8758E4B5…→5F7B3BCA…` | `sleep-test-v2/结果与判读.md` |
| 17 | 11-06 22:00:55 | v3 | 取消（键盘，约 2.3 s） | `0F18BC34…` 不变 | `sleep-test-v3/结果与判读.md`、pmset |
| 18 | 11-06 22:02:05 | v3 | 取消（键盘，约 6 s） | `0F18BC34…` 不变 | 同上 |
| 19 | 11-06 22:19:31 | hibernate 0 / standby 0 | cause 5；`0x1F` | `0F18BC34…→69926ED9…` | `sleep-test-hibernate-off/结果与判读.md` |
| 20 | 11-06 23:58:10 | 同上（无新变量） | cause 5；`0x1F`；125 s 后 boot | 23:23 的 boot → `A724CC88…` | 当前 pmset、`ioreg`（无落盘文档） |

**因此：macOS 侧“真正进入 S3 并正常恢复”的记录为 0。** 唯一能证明“确实进入过低功耗驻留”的是 17:25 轮 LED 熄灭 3.92 s 后复位，但那是**进入后复位**，不是恢复。

### 6.2 Linux：**有，且多次**

| 证据 | 内容 | 路径 |
|---|---|---|
| 2026-11-04 17:34Z deep S3 | `mem_sleep -> deep`；`t-before=1793813654`→`t-after=1793813688`（约 34 s）；`dmesg-after` 有 `suspend entry (deep)`、`ACPI: EC: EC stopped`、`Low-level resume complete`、`EC started`、`suspend exit`；boot ID 不变 | `work/linux-ec-对照/ec-sleep-observe-20261104-173414Z/`（`summary.txt`、`dmesg-after.txt`、`t-before`、`t-after`、`mem_sleep-after.txt`） |
| 2026-11-05 05:53Z deep S3 | boot ID 不变；`suspend_stats` success 0→1；161/161 trace；`sleep_returned rc=0`；睡前 0 次 ECW 写 | `work/linux-ec-对照/deep-S3跟踪结论-20261105.md`；原始 `~/Downloads/asus-ec-trace-20261105-055340Z---deep-sleep/` |
| 2026-11-06 12:14Z deep S3 + PMIO | `capture_exit=0`、`cleanup_failed=0`、deep S3 进入并成功返回、boot_id 不变；PM1/GPE0/SMI/WDT 终点值 | `work/linux-pmio-20261106/分析-Linux对照与EC-GPE-20261106.md`；原始 `asus-ec-trace-20261106-121437Z---deep-sleep.tar` |

### 6.3 有效对照清单

| 对照 | 是否有效 | 证据/边界 |
|---|---|---|
| **同机 Linux deep S3** | **是** | 三次成功记录（上表）；证明硬件/固件 S3 能力正常；不能直接推出 macOS 驱动兼容 |
| **正常重启 vs 睡眠失败 GEN_PMCON** | **是（测量对照）** | `0xd8fa3879` vs `0xd8da3879`，XOR=bit21；但位语义未在本机验证，且 `PWR_FLR/SUS_PWR_FLR=0` 与“断电”叙述冲突 |
| **`watchdog=0`** | **是** | 参数已核实生效；失败照旧 → 排除 VirtualSMC 看门狗；时间判读已作废 |
| **`hibernatemode 25`** | **是（不同路径）** | pmset 单变量；休眠也失败 → 排除“S3 维持特有”；不是 S3 成功对照 |
| **`v71 quiet`** | **是** | 单变量、普通启动资格、失败；只否定诊断 MMIO 读 |
| **`s3-cache-flush`** | **是（applied）** | 单变量、失败；但 thunk 执行未证 |
| **`EC0 _PRW`** | **是** | `ioreg` 确认 `acpi-wake-gpe=110`；失败 → GPE 0x6E 非充分条件 |
| **`ec-sleep-skip v2`** | **部分** | 单变量注入，但无 skip-count；v3 inert，不能当对照 |
| **GPU 无加速对照** | **否** | `work/` 中没有；总结 §4.1 的 `-noig`/全关栈在 `reference/` 历史中，且都不满足“有桌面 + 真实 S3” |
| **EC vendor 写“不写”对照** | **否** | v3 只证明一条路径不派发；phase1/2 未证 |

---

## 7. 审计结论（按证据强度排序）

1. **不要再把 3.92 s 当作所有轮次的常数**。下一轮若要继续，必须重新做 LED 秒表（或外部电流/电源灯记录），并同时记录“自动重启”还是“关机后手动开机”。
2. **macOS 侧没有 S3 成功样本**；Linux deep S3 是唯一可靠平台对照。任何“修好了”的声明都必须满足 §6.1 的三条标准。
3. **最有信息量的未闭合点**：
   - `AppleACPIEC::prepareForSystemSleepPhase1/2` 是否执行、写了什么（当前 v3 只证明 `handleSystemStateTransition` 不派发）；
   - RTC 闹钟是否真的写入 CMOS（需要“schedule 后 180 s”快照，而不是现在的 5 s/无快照）；
   - 失败轮中“自动重启”与“关机”两种形态的区分（v2 第二轮、23:58 轮）；
   - GPU 无加速对照仍缺（必须满足“有桌面 + 无 IONDRVFramebuffer 阻睡 + 真实 S3”）。
4. **可以正式结案的负方向**：VirtualSMC `watchdog=0`、PCH CWDT、`hibernatemode 25`、`hibernatemode 0+standby 0`、外置介质、v71 诊断 MMIO、末次 PM1 前 WBINVD（候选未证执行，但至少未修好）、EC0 `_PRW` 单独补 0x6E、EC vendor 写钩子 v1/v2/v3。
5. **文档清理建议**：把 `watchdog0` 的“1F 在 SLP_EN 前”、`KDP` 的“1F 是 EC/BIOS 写的”、`复位原因寄存器定位` 的旧位表标注为“已撤销”；把 `ec-sleep-skip` v3 文档的“真的进了 S3”改为“dark wake 内取消”；把 23:58 轮补一份独立判读与证据路径。

---

## 8. 关键证据索引

### 8.1 睡眠结果 JSON

- `work/ec-deepsleep-v2-20261105/sleep-test-1.json`、`sleep-test-2.json`、`sleep2-result.json`
- `work/v71-quiet-mmio-20261105/sleep-result.json`
- `work/s3-cache-flush-20261105/sleep-result.json`、`restore-receipt.json`
- `work/s3-wake-arm-audit-20261106/short-window-20261106/结果与判读.md`、`pmset-1735.raw`
- `work/s3-wake-arm-audit-20261106/wdt-sleep-test-20261106/结果与判读.md`
- `work/s3-wake-arm-audit-20261106/ec-prw-sleep-test-20261106/结果与判读.md`

### 8.2 构建/安装收据

- `work/ec-deepsleep-20261105/installation-receipt.json`（950 B）
- `work/ec-deepsleep-v2-20261105/installation-receipt.json`（867 B）、`disable-receipt.json`（526 B）
- `work/v71-quiet-mmio-20261105/installation-receipt.json`（865 B）
- `work/s3-cache-flush-20261105/installation-receipt.json`（1,148 B）、`restore-receipt.json`
- `work/s3-wake-arm-audit-20261106/cmos-install-20261106-174303/receipt.txt`
- `work/s3-wake-arm-audit-20261106/wdt-probe-install-20261106-175540/receipt.txt`
- `work/s3-wake-arm-audit-20261106/ec-prw-install-20261106-202605/receipt.txt`
- `work/ec-sleep-skip-20261106/install-20261106-211438/receipt.txt` 等 4 份

### 8.3 离线审计/源码差异

- `work/s3-exit-audit-20261105/低层交接链路审计-20261105.md`
- `work/s3-wake-arm-audit-20261106/审计修正与驻留时间-20261106.md`
- `work/s3-wake-arm-audit-20261106/审计与观测候选.md`
- `work/v71-quiet-mmio-20261105/source.diff`
- `work/s3-cache-flush-20261105/build-console.txt`、`verification.json`
- `work/linux-ec-对照/S3末次PM1写入前缓存写回-候选设计.md`
- `work/linux-pmio-20261106/分析-Linux对照与EC-GPE-20261106.md`

### 8.4 manifest / dump

- `src/probe/dumps/manifest-20261104-183709.json`（首个失败样本）
- `src/probe/dumps/manifest-20261104-194316.json`（hib25 失败）
- `src/probe/dumps/manifest-20261105-185546.json`（外置介质失败）
- `src/probe/dumps/manifest-20261106-234419.json`（唯一完整 180 s CMOS/WDT）
- `work/ec-deepsleep-20261105/ordinary-boot-probe/manifest-20261105-112553.json`（正常基线）
- `work/ec-deepsleep-v2-20261105/ordinary-boot-probe/manifest-20261105-113522.json`（正常基线）
- `work/v71-quiet-mmio-20261105/after-sleep-probe/manifest-20261105-161643.json`
- `work/s3-cache-flush-20261105/after-sleep-probe/manifest-20261105-164146.json`

---

*本文件为只读审计产出；未对 EFI、驱动、ACPI、RTC/CMOS、pmset 或电源状态做任何修改。*
