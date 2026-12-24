# 262 抢占补丁模板参数与重置路径 0x2580 覆写修复报告（2026-12-24）

## 1. 261 重启后验收结果（`19:54:40` → `20:24:25`，运行 30 分钟）

- **已加载内核**：`com.StezzaPilot.NootedGreen (1.0.0) 69FEBF8D-C5E3-3208-9C81-27AADE16E919`（`261`）
- **VBL 下溢守卫（`260` 合并项）**：`asus-vbl-delay-guard = "armed"`、`xe-vbl-guard-armed = 1`、`calls = 12`、`bad-params = 0`、`slow-calls = 0`、`max-us = 7596`（正常，远低于 25 ms 上限）
- **`258` 用户态库**：`libv9av1_autoload.dylib` 与 `libv9mtlinitfix.dylib` SHA-256 均未漂移
- **`261` 新增诊断立功捕获两项真实缺陷**：
  1. **`xe-preempt-patch-ok = 0`**：`LookupPatchPlus const patchPreempt[] = {{activeKext, ASUSPreemptPolicy::kStartPreemptFind, r_preempt, sizeof(r_preempt), 1}};` 中 `r_preempt` 为非 const 数组 `uint8_t[17]`，匹配到了 `(find[N], replace[N], count, skip)` 模板重载（等价于 `count=17, skip=1`），**直接跳过了 `0x25166` 的唯一命中**（与历史 `xe/topo5` 注释完全同类）。因此 `startGraphicsEngine` 仍先向 `0x2580` 写入了 `0x00070003`。
  2. **`195654.gpuRestart`（开机后 2 分钟，Class B，`WindowServer ctx 7`，`PIPE_CONTROL 0x7a000004`，`DSS0/1 = 0x8610f067`）证实**：
     - `[0x20ec] = 0x00000012`（bit 0 已关）
     - **`[0x2580] = 0x00000003`**（虽 `xe-v9p-2580 = 4`，但因 `0x25166` 未打补丁且 `kern_gen11.cpp:10834 / 12959 / 13609` 仍硬编码 `GEN9_PREEMPT_GPGPU_THREAD_GROUP_LEVEL (0x2)`，`0x2580` 被退回 `0x03`！）
     - 此后 `19:56:54` → `20:24:25`（约 27.5 分钟）**0 新增 `.gpuRestart`、0 `.spin`、0 `.panic`**（`xe-rec-wa-last-mask = 7679 = 0x1dff` 恢复后已重施 `0x2580 = 0x00070004`）。
- **`0x7304`（`Wa_1409142259`）诊断结果**：`xe-v9p-mcr = 0x80000000`、`xe-wa-boot-7304-post = 0`（启动刚返回时读 0）、`xe-wa-rec-7304-post = 512 (0x0200)`（恢复/稳态时 bit 9 已置位）。

## 2. `262` 修复内容（相对 `261` 仅改 `kern_gen11.cpp`）

- 候选 kext：`NootedGreenK3502ZAV32PreemptWaFix2.kext`（`1.32.4`）
- `module_uuid`：`773173F1-C8D6-37EA-B5FC-F884096C1090`
- `sha256`：`c71cedebe53c80fabafe870ba92f53afa04a45dec1ed2bdaedeab4a8be16058a`
- `info_plist_sha256`：`58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2`
- `warning_count=236`、`undef_count=412`、`kpi_gate_passed=true`、`NM_U_PARITY_OK`、`source_manifest_unchanged=true`
- **具体修改**：
  1. `kern_gen11.cpp` `patchPreempt`：显式 `static_cast<const uint8_t *>` 并传 `sizeof(r_preempt), 1, 0`，确保命中指针构造函数（`size=17, count=1, skip=0`），修复 `xe-preempt-patch-ok` 为 `1`。
  2. `kern_gen11.cpp` `L10834`、`L12959`（`applyPreStopEngineWorkarounds`）、`L13609`：全部改为读取 `getPreemptDecision()`，按当前策略设置 `GEN8_CS_CHICKEN1 (0x2580)` 的 `COMMAND_LEVEL`（或 opt-out 时的 `THREAD_GROUP_LEVEL`）及 `objOff` bit 0 清除，杜绝重置/上下文路径把 `0x2580` 覆写回 `0x02`/`0x03`。

## 3. 部署、回滚与验收

```bash
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/262-抢占补丁模板与重置覆写修复-20261224/deploy/deploy_262_efi.py" --apply
```
> 锁定 `/dev/disk0s1`（`0CAEC23A-...` / `3187D322-...`），`PREV_KEXT = NootedGreenK3502ZAV32PreemptWaFix.kext`（`261`），备份 `config.before-v32preemptwafix2-20261224.plist`。完成后请重启。
> 回滚：同命令改为 `--rollback`。

重启后重点核验：`xe-preempt-patch-ok = 1`、`xe-v9p-20ec = 18`、`xe-v9p-2580 = 4`、`asus-vbl-delay-guard = "armed"`，以及如再出现 `.gpuRestart` 时 `[0x2580]` 是否已保持为 `0x00000004`。
