# 260：`TimeCriticalDelayTillVBL` 32 位下溢死锁修复与全通道 `IDX-TIMEOUT` 诊断

- **基线来源**：完整拷贝自 `259-V32WaitMask与Idx32诊断内核修复-20261223/`（未改动 `01-当前已验证基线/`、`255/`、`258/` 或 `259/`）。
- **构建产物**：[NootedGreenK3502ZAV32VblFix.kext](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/kernel/candidate-build/NootedGreenK3502ZAV32VblFix.kext)（`1.32.2`）
  - UUID：`A04E87BF-942A-304D-B3D0-88E591D33B84`
  - SHA-256：`9396c92b909890af312b1e192946ebe3bd6562f7cead484e7593ee246a1b36ea`
  - `Info.plist` SHA-256：`58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2`（与 `255`/`259` 一致）
  - `warning_count=236`（0 新增）、`undef_count=412`（`NM_U_PARITY_OK` vs `259`）、`kpi_gate_passed=true`、`source_manifest_unchanged=true`

## 一、源码改动（仅 3 个文件）

1. **新增** [ASUSVblDelayGuard.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/kernel/source/ASUSVblDelayGuard.hpp)（**P0**）：
   - 严格校验 `AppleIntelTGLGraphicsFramebuffer` 的 `ASUSDisplay13::donorUUID`、`0x7048a` 符号与 5 处唯一字节签名（均已核对 `count_in_fb=1`）。
   - 在 `0x70666..0x7069a`（53 字节，无内部跳转目标、无重定位）内联修复：
     - `0x70666` 活跃期 >89% 直接跳 `0x706b4`（跳过 `clock_delay_until`）；
     - 保留 `0x70668: incq (%rsi)`；
     - `curDsl >= targetLine`（下溢或 0）跳 `0x706b4`；
     - 无符号 `mull %r14d` 检溢出（`edx != 0`）、检 0、硬封顶 `<= 25000 us`（超出跳 `0x706b4` 进有界 scanline 轮询）；
     - 正常帧按 `raw_us - raw_us / 5`（上限 `20000 us`）写回 `rdi` 与 `-0x40(%rbp)`。
   - 同时挂载轻量 `RouteRequestPlus` 包装：拒绝 `refreshHz <= 0 || refreshHz > 1000 || vdisplay == 0`（防 `#DE` 除零），统计耗时并节流打印 `XeNG VBL-SLOW`（`>= 30 ms`，上限 32 条/启动）。支持 `-ngreennovblguard` 关闭开关。
2. **修改** [ASUSUiTimeoutDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/kernel/source/ASUSUiTimeoutDiag.hpp)（**P1**）：
   - 将只读 `result == nullptr` 日志扩展到全部 `0..63` 通道（覆盖 `idx=7`、`idx=32`、`idx=39`），补充 `XeNG IDX-TIMEOUT-OBS`（含 `reused`、`valid`、`ringOk`）与 `XeNG IDX-TIMEOUT-BUSY`（`owner` 争用路径），共享 2s/通道节流与 64 条/启动上限；`strandedDiag` 唤醒逻辑仍严格限制在 `[24, 36)`。
3. **修改** [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/kernel/source/kern_gen11.cpp)：
   - 引入并调用 `ASUSVblDelayGuard::install(...)`（与 `installAsusProcessInterrupt` 同位）。
   - 发布 `xe-idx-timeout-logs`、`xe-vbl-guard-armed`、`xe-vbl-guard-wrapped`、`xe-vbl-guard-calls`、`xe-vbl-guard-bad-params`、`xe-vbl-guard-slow-calls`、`xe-vbl-guard-max-us` 与根节点 `asus-vbl-delay-guard`。

## 二、验证结果

- **实机机器码单元测试** [test_vbl_guard_unit.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/tests/test_vbl_guard_unit.cpp)（`-Wall -Wextra -Werror`，`-O2` 与 `ASan+UBSan` 均 PASS）：
  - **`259` 对照组（真实执行原 `kFindBytes`）**：`dsl=0x1fff` → `3,865,448,557 us`（**~64.4 分钟**）；`dsl=target+1` → `3,865,470,562 us`（**~64.4 分钟**）。（注：原指令 `mulq 0xCCCCCCCCCCCCCCCD; shr $3` 系数实为 `0.9x`。）
  - **`260` 修复组（真实执行 `kReplaceBytes`）**：覆盖 `0x1fff` 下溢、`target+1` 下溢、`==target`、32 位乘法溢出、`usPerLine=0`、30000/25001 us 封顶、25000→20000 us 边界、120Hz/60Hz 正常帧、`0x70668` 入口、>89% 跳过、1 us 下界、`rbx/r12/r13/r15` 寄存器完好性及全部边角组合 fuzz；`validParams` 与 `shouldLogNullTimeout`（`idx=7/32/39` 节流与 64 条上限）全部 PASS。
- **二进制签名核验**：`kPrologueBytes`、`kFindBytes`、`kTailCheck1/2/3Bytes` 全部在目标偏移精确匹配且唯一（`count_in_fb=1`）。
- **KPI / 符号门禁**：`NM_U_PARITY_OK`（相对 `259` 零新增未定义符号）。

## 三、EFI 部署与回滚

脚本：[deploy_260_efi.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/deploy/deploy_260_efi.py)（动态锁定内置 `/dev/disk0s1` `ESP_EFI`，`DiskUUID=0CAEC23A-5C56-4531-8743-945C0AEE88F2`、`VolumeUUID=3187D322-C7F1-3A91-8B7C-EBEBBC861DD7`，拒外置 U 盘 `44850DE5-...`，保留 `259` `NootedGreenK3502ZAV32WaitFix.kext` 随时可回滚）。

```zsh
# 可选：只读检查
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/deploy/deploy_260_efi.py" --inspect

# 正式写入（完成后重启生效）
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/deploy/deploy_260_efi.py" --apply

# 回滚至 259（重启生效）
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/260-VBL下溢死锁修复与全通道Idx诊断-20261224/deploy/deploy_260_efi.py" --rollback
```
