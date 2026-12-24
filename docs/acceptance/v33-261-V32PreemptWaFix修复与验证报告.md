# 261 VBL 下溢死锁 + RCS 抢占策略一致性与 WA 诊断修复报告（2026-12-24）

## 1. 制品与基线信息

- 工作区：`/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/261-VBL与抢占修复及WA诊断-20261224`
- 候选内核扩展：`NootedGreenK3502ZAV32PreemptWaFix.kext`（`1.32.3`）
- `module_uuid`：`69FEBF8D-C5E3-3208-9C81-27AADE16E919`
- 二进制 SHA-256：`e885d55392b1057ec6846d04dfcec2c348878f6eb3cb62bd9dd8ec076ab86481`
- `Info.plist` SHA-256：`58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2`（与 `255`/`259`/`260` 一致）
- `warning_count`：`236`（0 新增告警，门禁 `<= 250`）
- `undef_count`：`412`（相对 `260` `NM_U_PARITY_OK`；相对 `V30` 仅新增 `_IOLockFree`；相对 `V31KpiFix` 0 回归）
- `kpi_gate_passed`：`true`
- `source_manifest_unchanged`：`true`
- 保留未动目录：`01-当前已验证基线/`、`255/`、`256/`、`258/`、`259/`、`260/`

## 2. 合并内容与根因证据

本版在 `259`（已在线运行）之上完整合并 `260` 并新增 `261` 修复：

### 2.1 继承自 `260`（已证明根因，待用户部署生效）
1. **`ASUSVblDelayGuard.hpp`**：修复 `AppleIntelBaseController::TimeCriticalDelayTillVBL`（`0x70666..0x7069a`，53 字节内联补丁 + `RouteRequestPlus` 入口参数校验）32 位无符号下溢导致的约 64.4 分钟持锁死锁（`2026-12-24 17:56:51` watchdog 重启根因）。独立关停参数：`-ngreennovblguard`。
2. **`ASUSUiTimeoutDiag.hpp`**：将只读 `IDX-TIMEOUT-OBS` / `IDX-TIMEOUT-BUSY` 日志覆盖所有 `idx < 64`（共享每通道 2s 节流、每次启动上限 64 条），唤醒逻辑保持仅限 `[24, 36)`。

### 2.2 新增 `261`：RCS 抢占策略一致性修复（针对 25 份 `.gpuRestart`）
截至 `2026-12-24 19:23:47`，磁盘共有 **25** 份 `.gpuRestart`（新增 `192347` 为 Class B，`WindowServer ctx 7`，`IPEHR=0x7a000004`，`DSS2/3 INSTDONE_ROW=0x8610f067`）：
- **Class A（13/25）**：`RCS` 卡死在 `IPEHR=0x61040001`（`GPGPU_CSR_BASE_ADDRESS`，细粒度抢占 CSR 状态命令）、`ACTHD=0x0a000140`、`INSTPS=0x00002801`、`INSTDONE_CS=0xffffffff`、`DSS0..4=0xffffffff`（管线空闲，CS 命令解析器停在 CSR 配置）。
- **Class B（8/25，含最新 `192347`）**：`WindowServer ctx 7`，`RCS IPEHR=0x7a000004`（`PIPE_CONTROL`），成对 `DSS0/1` 或 `DSS2/3 INSTDONE_ROW=0x8610f067`。
- **已验证硬件与代码不一致**：
  - `AppleIntelTGLGraphics::startGraphicsEngine`（`0x25166..0x2519b`）写入 `0x20ec=0x10001`（bit 0 = 1）和 `0x2580=0x70003`（bit 0 = 1 3D 对象级抢占；bits 2:1 = 01 线程组级抢占），`0x20e0` 已由 `V163`/`V164` 清零（25/25 转储均为 `0x00000000`）。
  - 实时 `ioreg`（`xe-v9p-20ec=19`, `xe-v9p-2580=3`）与 **24/25** 份转储均为 `0x20ec=0x13`、`0x2580=0x03`；另 **1/25**（`2026-12-17-223825`，Class A）为 `0x2580=0x01`（`bits 2:1=00`，Mid-Thread 抢占，因 `0x2580` 位于 `FORCE_TO_NONPRIV4=0x24e0` 白名单内）。
  - 旧代码 `V504` 将 `0x2580` 写成 `0x02`（bit 0 = 0），与 `startGraphicsEngine` 的 `0x03` 及 `0x20ec` bit 0 = 1 相互矛盾。
  - 旧代码即便开启 `-ngreengpgpucmd`，`startGraphicsEngine` 后写与 `ASUSAdlpRenderWaRestore::applyDetailed` 也仅用掩码 `0x0006`（未清 bit 0），且 `0x20ec` 仅用掩码 `0x0002`（未清 bit 0）。
- **改动文件（相对 `260` 仅 3 个源文件）**：
  1. 新增 `kernel/source/ASUSPreemptPolicy.hpp`：统一 `startGraphicsEngine` 17 字节补丁（`0x25166`，二进制唯一命中）、`startGraphicsEngine` 后写、`V504` `IGVector` 改写、恢复路径 `applyDetailed`。默认策略（`xeFix && rcsWa`）：
     - `0x20ec` 写 `0x00030002`（关 bit 0 对象级抢占，保 bit 1 `FF_DOP_CLOCK_GATE_DISABLE`）。
     - `startGraphicsEngine` 内 `0x25166` 馈入 `0x25199: orl %edx, %ecx` 的 `%edx` **严格只携 `0x00010000`**（避免 `ecx=0x60002 | edx=0x70004` 产生非法 `bits 2:1=11`）。
     - `startGraphicsEngine` 后写与恢复路径 `0x2580` 写 `0x00070004`（关 bit 0 `3D_OBJECT_LEVEL`，置 `bits 2:1 = 10` `GEN9_PREEMPT_GPGPU_COMMAND_LEVEL`）。
     - `V504` 对 `0x20ec` 执行 `(cur | 0x2) & ~0x1`，对 `0x2580` 写 `0x00000004`。
     - 独立关停 boot-args（优先级高于显式启用参数，无需重编即可回退单项）：
       - `-ngreenkeepobjp`：保留 `3D_OBJECT_LEVEL` bit 0
       - `-ngreennogpgpucmd`：保持线程组级（`0x2`），不切到命令级（`0x4`）
       - `-ngreennorcswa`：停用默认 RCS WA / 抢占覆写
  2. 修改 `kernel/source/ASUSAdlpRenderWaRestore.hpp`：为 `Config` 增加 `bool objPreemptOff = false;`（兼容原有 6 参数聚合初始化），恢复路径同时清除 `0x20ec` bit 0 与 `0x2580` bit 0。
  3. 修改 `kernel/source/kern_gen11.cpp`：接入 `getPreemptDecision()`（无静态可变竞态），并补齐只读诊断属性：
     - `xe-v9p-20e0`、`xe-v9p-20e4`、`xe-v9p-mcr`（读取 `0xfdc`，用于排查 `0x7304` `Wa_1409142259` 启动期 `b12=5` `ReadbackMismatch` 而恢复期 `b12=1` `AlreadySatisfied` 的原因）
     - `xe-wa-boot-7304-post`、`xe-wa-rec-7304-post`
     - `xe-preempt-ffdop`、`xe-preempt-objoff`、`xe-preempt-gpgpucmd`、`xe-preempt-patch-ok`

> **实事求是说明**：`TimeCriticalDelayTillVBL` 32 位下溢死锁已严格证明并完成机器码级验证；抢占配置不一致与细粒度抢占开关已用转储 + 反汇编证实，对 **Class A（`0x61040001`）** 高度相关，但对 **Class B（`0x8610f067`）** 及整体 `.gpuRestart` 归零效果必须以部署重启后的实机浸泡验证为准。

### 2.3 未改动项说明
- `0x9424 = 0xfffffffe`（`Wa_14015795083`）：25/25 转储与在线值一致，属 ADL-P 硬件/固件锁定位，未强行改写。
- 未加入未经本机/反汇编/i915 证实适用范围的推测性 WA（如未确认 ADL-P 是否必需的 DG2 项）。

## 3. 验证结果

| 验证项 | 命令/方式 | 结果 |
| --- | --- | --- |
| 抢占策略与 x86-64 补丁机器码单测（`-O2`） | `test_preempt_policy_unit.cpp`（`mmap` RW→RX 实跑 17 字节补丁 + `orl %edx, %ecx`） | `ALL PREEMPT POLICY UNIT TESTS PASSED` |
| 抢占策略单测（`ASan + UBSan`） | 同上 `-fsanitize=address,undefined` | `ALL PREEMPT POLICY UNIT TESTS PASSED` |
| VBL 守卫与 P1 诊断单测（`-O2` & `ASan + UBSan`） | `test_vbl_guard_unit.cpp` | `TEST_VBL_GUARD_AND_P1_DIAG_ALL_PASS`（均通过） |
| 源码差分检查 | `diff -rq` 对比 `260/kernel/source` | 仅预期 3 文件变更 |
| 内核构建与 KPI 符号门禁 | `kernel/build.py` | `kpi_gate_passed=true`, `warning_count=236`, `undef_count=412`, `NM_U_PARITY_OK` |
| 部署脚本语法与 dry-run | `py_compile` + `deploy/deploy_261_efi.py --dry-run` | `DRY_RUN_EFI_OK`, 锁定 `/dev/disk0s1`（`0CAEC23A-...` / `3187D322-...`），`prev_kext=NootedGreenK3502ZAV32VblFix.kext`（`260` 已写入 EFI 但未重启；`259` 仍保留在内存及磁盘上） |

## 4. 部署、回滚与重启后验收

### 4.1 部署命令（需用户在终端通过指纹/密码执行 `sudo`）
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/261-VBL与抢占修复及WA诊断-20261224/deploy/deploy_261_efi.py" --apply
```
> 完成后请**重启**。在重启后验收通过前，请勿删除 `disk0s1` 上的 `NootedGreenK3502ZAV32VblFix.kext`（`260`）与 `NootedGreenK3502ZAV32WaitFix.kext`（`259`）。

### 4.2 回滚命令（如出现异常）
```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/261-VBL与抢占修复及WA诊断-20261224/deploy/deploy_261_efi.py" --rollback
```
或在 OpenCore 启动参数中临时加 `-ngreenkeepobjp` / `-ngreennogpgpucmd` / `-ngreennovblguard` 单独关闭某一项。

### 4.3 重启后验收命令
```bash
kmutil showloaded --list-only | grep -i NootedGreen
ioreg -rw0 -c IntelAccelerator | grep -E "xe-v9p-20ec|xe-v9p-2580|xe-v9p-20e0|xe-v9p-20e4|xe-v9p-mcr|xe-preempt-|xe-wa-(boot|rec)-(reasons|7304-post)|xe-vbl-guard|asus-vbl-delay-guard|xe-idx-timeout-logs"
ls -lt /Library/Logs/DiagnosticReports/*.gpuRestart | head -n 10
```
预期：`xe-preempt-patch-ok = 1`、`xe-v9p-20ec = 18`（`0x12`）、`xe-v9p-2580 = 4`（`0x04`）、`xe-v9p-20e0 = 0`、`asus-vbl-delay-guard = "armed"`，并观察 `xe-wa-boot-7304-post` 与 `xe-v9p-mcr` 的精确值及后续是否再新增 `.gpuRestart`。
