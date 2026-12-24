# V32WaitFix (`1.32.1`) 内核修复与验证报告

日期：2026-12-23  
独立工作区：[259-V32WaitMask与Idx32诊断内核修复-20261223](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223)  
基线来源：`255-v31KpiFix三次审计全面修复与部署-20261222`（当前运行内核 `NootedGreenK3502ZAV32AuditFix.kext`，UUID `0476EF63-14A2-392C-8A61-CB7290A45671`）。  
保护边界：未改动 `01-当前已验证基线/`、`255/`、`256/`、`258/`、`EFI` 或 `/Library/GPUBundles/`。

---

## 一、修复与增强项（仅修改 5 个内核源文件）

1. **`V32-P0-1`：`xeEvalWait` 读错结构体偏移导致静默擦除 `waitMask` 位**
   - [ASUSRcsPriSched.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/source/ASUSRcsPriSched.hpp)：抽离 `atomicRestoreBitsWithPredicate`，新增 `waitItemSubset` 与 `atomicRestoreWaitBits`。
   - [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/source/kern_gen11.cpp)：`xeEvalWait` 改用 `atomicRestoreWaitBits(waitMaskPtr, restoreBits, cs)`，直接校验 `CommandStreamer` 的 wait-item 槽位 `cs + 0x1400 + b*0x20`，不再误读 `cs + 0x4c0`（原 `IGScheduler5::kSchedBindCountBase`）。
2. **`ASUSCsbSemWaitFix`：`el0Tail == 0` 假阳性快路径与地址溢出校验**
   - [ASUSCsbSemWaitFix.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/source/ASUSCsbSemWaitFix.hpp)：将 `imgHead == el0Tail` 改为 `(el0Tail != 0u || imgTail == 0u) && (imgHead == el0Tail)`，并补齐 `stampBase + waitOff` 与 `stampBase + curWaitOff` 的溢出与 `isKptr` 校验。
3. **`idx=24..35`（含 `stampIdx=32`）只读诊断增强（零硬件写、零伪造 stamp、不改既有 ABI）**
   - [ASUSStrandedChannelDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/source/ASUSStrandedChannelDiag.hpp)：保持 `sizeof(Observation)==80` 与 `sizeof(State)==1344` 不变；新增 `detectOrphanWaitItem()`（探测 `waitItems[idx] != NULL` 但 `waitMask` 对应位为 `0` 的丢失位现象）和 `shouldLogNullTimeout()`（每通道 2s 节流、每启动上限 64 条）。
   - [ASUSUiTimeoutDiag.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/source/ASUSUiTimeoutDiag.hpp)：在 `rescueAfterNative()` 遇到 `NULL` 超时时记录节流 `IOLog`（`XeNG IDX-TIMEOUT ...`），打印 `bank/f1c3c/empty/pend/waitQ/workQ/waitItem/orphanW/wMaskBit/wTgt/wStamp/wDone/wSat/head/tail/valid`。
   - [kern_gen11.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/source/kern_gen11.cpp)：新增 IORegistry 属性 `xe-stranded-orphan-wait-item`。

> 已知边界：本版本修复了在线 `255` 内核中已实锤的两个缺陷并补齐 `idx32` 重启前诊断日志，但尚未修改原生 `restart_channel(32)` 跳过行为，也未启用 `ngreenV130=4`（保持 `ngreenV130=1` 不变）。若后续仍出现 `stampIdx=32` 卡顿，`XeNG IDX-TIMEOUT` 日志会直接给出当时的等待队列/目标 stamp 现场。

---

## 二、构建、签名与 KPI 门控

- 产物：[NootedGreenK3502ZAV32WaitFix.kext](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/kernel/candidate-build/NootedGreenK3502ZAV32WaitFix.kext)（`MODULE_VERSION=1.32.1`，保留 `255` 的 `Info.plist` 原样：`SchedulerType=5`、`OSBundleRequired=Safe Boot`）
- **Mach-O UUID**：`28FBEAFC-31DD-3499-BE64-CF35CCF8C6B3`
- **二进制 SHA-256**：`0db75492a99787e2026391c438b5997d8dddd59e35a66d64f6001fc4c39c354f`
- **Warning 数**：`236`（与 `255` 持平，新增 0）
- **KPI 未定义符号**：`412`（与 `255` 逐行完全一致，无 `_mp_disable_preemption`/`_mp_enable_preemption`）
- **签名与源清单**：`codesign --verify --deep --strict` 通过，`source_manifest_unchanged=true`

---

## 三、单元测试（`-Wall -Wextra -Werror` + `ASan/UBSan` + `255` 对照组）

测试源码：[test_v32waitfix_unit.cpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/tests/test_v32waitfix_unit.cpp)
- **`255` 对照组**：精确复现 `V32-P0-1`（`waitMask=0x0`，live 位 `1` 与 `32` 被误清）及 `el0Tail==0` 假阳性（`imgTail=0x80` 仍误返回 `PassThrough`）。
- **`259`（`-O2` 与 `ASan+UBSan`）**：全部通过（正确恢复位 `1` 与 `32`、清理已解绑位 `5/32`、`el0Tail==0` 且 `imgTail=0x80` 正确补 `0x880`、流水线 `el0Tail==imgHead` 与 `imgTail==0` 保持 `PassThrough`、地址溢出被拒绝、`detectOrphanWaitItem` 与 `shouldLogNullTimeout` 节流逻辑正常、ABI 不变）。

---

## 四、EFI 部署与回滚（已通过 `--dry-run`，锁定内置 NVMe UUID）

脚本：[deploy_259_efi.py](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/deploy/deploy_259_efi.py)  
锁定目标：动态枚举 `diskutil list -plist` 并严格锁定内置 NVMe `ESP_EFI` `/dev/disk0s1`（`DiskUUID=0CAEC23A-5C56-4531-8743-945C0AEE88F2`, `VolumeUUID=3187D322-C7F1-3A91-8B7C-EBEBBC861DD7`，与 `257-EFI启动菜单修复-20261223` 一致；旧 `disk0s9` / `9C84351A-...` 已随分区整合消失），拒绝外置 U 盘 EFI（`44850DE5-...`）。写入前校验 `NootedGreenK3502ZAV32AuditFix.kext` 在 `EFI/OC/config.plist` 中已启用且空间充足，保留该 kext 供随时回滚，仅切换 `Enabled` 状态，并备份至 `config.before-v32waitfix-20261223.plist`。

```zsh
# 部署（需手动输入 sudo 密码，完成后重启生效）
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/deploy/deploy_259_efi.py" --apply

# 重启后核验
kmutil showloaded | grep NootedGreen
ioreg -lw0 -r -c IntelAccelerator | grep -E "xe-stranded-orphan-wait-item|xe-csb-sem-fix-on|xe-rec-resets"

# 回滚至 255（重启生效）
sudo python3 "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/259-V32WaitMask与Idx32诊断内核修复-20261223/deploy/deploy_259_efi.py" --rollback
```
