# 237 — GPU 复位后 L3 / MOCS 与 Render 寄存器恢复修复（CCS6）工程报告

> **状态**：离线构建、独立复现、全量回归与模拟部署/回滚全部通过；**未触碰内部 `disk0s10` EFI、未修改 `/Library/GPUBundles`、未执行重启或任何压力测试**，等待用户审批安装。

---

## 1. 问题现象与实机根因定位

### 1.1 实机现象（CCS5 跑完 Geekbench 7 后）
- 在 `2026-12-18 10:20:53`，CCS5 实机成功救活了 Geekbench 7 Metal 期间一次真实的 RCS 复位（`Antigravity Helper` ch1 签名 803 -> `GDRST(0x2)` 冲掉兄弟 CCS 通道 ch30 的 15 个在途 stamp `201/216`），`xe-ccs-sib-tail-fixes = 1`，11 ms 内原生硬件全部跑完，**0 超时、0 孤儿死循环、Geekbench 跑分升至 1293**。
- 但复位存活后用户反馈：**原生 Finder / 终端窗口拖动、缩放掉帧发卡，打字正常，退出 Geekbench 也无法恢复**（重启前持续存在）。
- 实机采证排除常见假因：
  - `xe-gt-cur-floor-mhz = 1500 MHz`（无降频）、`AC Power 100%`、`CPU_Speed_Limit = 100`、`1440x810 @ 120.00Hz`、Swap `0`、无新 GPU 复位/超时。
  - **关键异常**：拖动原生 Finder 窗口时，`xe-gt-busy-pct` 骤升至 **63%**（正常仅 2–5%），`PerformanceStatistics.hardwareWaitTime` 暴涨 **+655 ms**（`58 ms -> 713 ms`）。

### 1.2 `AppleIntelTGLGraphics` 反汇编根因实锤
对本机 `/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics`（SHA-256 `1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2`）进行启动路径与复位路径完整审计：

1. **开机初始化写入的 L3 / MOCS 与 Render 寄存器**：
   - `IGMemoryManager::initCache()`（`0x00fe1a..0x00ff55`）：把 32 个 DWORD 常量表 `g_cInitGfxL3ControlRegisters`（`0xa00d0`，全部 32 项非零，其中 `0xB060..0xB08C` 即 MOCS 32..55 为 `0x00300030` **L3 Write-Back Cacheable**）写入 `LNCFCMOCS[0..31]`（`0xB020..0xB09C`，属 `FORCEWAKE_RENDER`）。
   - `IntelTGLMemoryManager::initGTL3Layout()`（`0x4ba56`）：写入 `0xB134 = 0xD0000020`（L3 分配配置）、`0xB138 = 0x0`（`FORCEWAKE_RENDER`）。
   - `IntelTGLMemoryManager::initMOCSTableEntries()`（`0x4ba7c`）：把 64 个 DWORD 常量表 `g_cInitGfxMemoryInterfaceControlRegisters`（`0xbecd8`）写入 `GLOBAL_MOCS[0..63]`（`0x4000..0x40FC`，`FORCEWAKE_GT`）。
   - `IntelAccelerator::startGraphicsEngine()`（`0x25100..0x25fa0`）：写入 21 个仅开机初始化的 Render/L3 非掩码与掩码 chicken 寄存器（`0xB000`, `0xB100`, `0xB104`, `0xB118`, `0xB11C`, `0xB404`, `0xB43C`, `0x94D4`, `0x9528`, `0x2214`, `0x2248` 以及掩码寄存器 `0x7014`, `0x7300`, `0x7304`, `0xE180`, `0xE184`, `0xE4F0`, `0xE5F0`, `0x5584`, `0x25A4`, `0x83A4`）。
2. **复位恢复表的致命遗漏**：
   - `IntelAccelerator::populateResetRegisterList()`（`0x28fc8..0x29c50`）构造的 `_rcsResetRegisters`（32 项）与 `_ccsResetRegisters`（4 项）中，**完全不包含 `LNCFCMOCS 0xB020..0xB09C`、`0xB134/0xB138` 及上述 21 个 Render/L3 寄存器**；且 `IGHardwareRingBuffer::resetGraphicsEngine()`（`0x43576..0x43885`）复位后**从不重新调用 `initCache()`**。
3. **Intel Gen12 / ADL-P 硬件行为**：
   - `GDRST(0x2)`（`GEN11_GRDOM_RENDER`）会将 Render 域内的 `LNCFCMOCS[0..31]` 与 `0xB134` 等寄存器全部清零回退为硬件复位值（**L3 Cache Bypass / Uncached DRAM**）。
   - 结果：一旦机器经历过一次 `GDRST(0x2)` 并成功存活，后续所有 WindowServer / CoreAnimation 原生窗口合成、高斯模糊与缩放全部失去 L3 缓存（带宽与延迟退化 5–10 倍），直到下次整机重启重新跑 `initCache()` 才会恢复。

---

## 2. CCS6 修复架构与安全边界

在完整继承 `v26 + CCS1–CCS5` 的基础上，新增独立头文件 [ASUSPostResetL3MocsRestore.hpp](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/source/ASUSPostResetL3MocsRestore.hpp)（仅改动 3 个源码文件，零新增 KernelPatcher 路由，零新内核符号）：

1. **零硬编码、黄金快照防降级 (`snapshot`)**：
   - 在 `xeRecResetGraphicsEngine` 进入 `GDRST(0x2)` 之前、已持有 `SafeForceWake(acc, true, 7)`（Render + Media + GT 全域）时，于 `xeRecExSnapshot` 内采样：
     - 32 项 `LNCFCMOCS`（`0xB020..0xB09C`）、23 项 boot-only Render/L3 控制与 chicken 寄存器（均经静态审计位于 `FORCEWAKE_RENDER` 且与 `_rcsResetRegisters` 零重叠）、以及 64 项 `GLOBAL_MOCS`（`0x4000..0x40FC`，`FORCEWAKE_GT`）。
   - **严格准入门槛**：要求 `RCU_MODE` 健康、全部 32 项 `LNCFCMOCS` 无 `0xffffffffu` 总线故障、且 `0xB060..0xB08C` 中至少 8 项非零；一旦持有黄金快照，若后续采样见 `0xB134 == 0` 或不可读，直接拒绝覆写，防止已被抹除的状态污染黄金快照。
   - 刻意排除 `0xB10C`（依赖 MCR `0xFDC` steering）与 `0xB120`（特殊双写序列），杜绝 MCR 误导向风险。
2. **复位后 ELSP 重提交前幂等差分恢复 (`restore`)**：
   - 接入 `xeRecExFix(acc, mmio)`（位于 `kXeRecEx[0..4]` 恢复之后、`xeRecReapplyAdlpRenderWa` 之前），在 `xeRecProc`（Apple `IGScheduler5::processGPUReset` 重新提交任何 ELSP 之前）立刻执行：
     - 仅对**实测发生漂移/清零**的寄存器回写黄金值，对未受影响的 `GLOBAL_MOCS` 或值一致寄存器执行 **0 次 MMIO 写**；
     - 对所有掩码寄存器采用精准位差分 `((diff << 16) | (target & diff))`，未变化位及保留位写掩码恒为 `0`；
     - `0x7304` 同时保住 Apple 的 bit 11（`0x0800`）与 `ASUSAdlpRenderWaRestore` 的 bit 9（`0x0200`）；
     - 每次写入后即时回读校验并记录 `lastMismatches`；
     - 仅在 `did != 0` 时更新遥测，确保 `xeRecResetGraphicsEngine` 第二次幂等调用 `xeRecExFix` 时执行 0 写入且完整保留首次恢复的 `b060Wiped` / `b134Wiped` 实测诊断值；
     - `xeRecExFix` 返回掩码使用无冲突的 `bits 5..7`（`l3Did << 5`，与 `bits 0..4` 及 `0x100` 零重叠）。
3. **13 个原子遥测键**：
   - 在 `xeFwIdleWorker` 发布 `xe-rec-l3mocs-{snap-ok,restores,lncf-changed,lncf-verified,other-changed,other-verified,mismatch,b060-pre,b060-wiped,b060-post,b134-pre,b134-wiped,b134-post}`，总计使用 `304 / 320` 个诊断槽位，余量 16 槽。
4. **红线全量坚守**：
   - 保持 `native-stamp-only`（零 CPU 伪造 GPU stamp）、不改动 v26 GT 频率策略 / ExecList 调度 / `boot-args` / 用户态驱动。

---

## 3. 构建、复现与全量双模式验证结果

| 检查项 | 结果 | 关键指标 / 证据 |
|---|---|---|
| 候选构建 (`candidate-build`) | **PASS** | `NootedGreenK3502ZAV26CCS6.kext`，UUID `02866AD2-4B7E-3800-9D42-BC4662331453`，SHA-256 `883f7177b4b10da34f3954cb3a648f32cf326cf2745bcff10c3547b4822b9cf2` |
| 独立复现 (`independent-check`) | **PASS** | UUID `F4D794E5-2834-3994-9652-B286305E3E00`；11 个 Mach-O 段地址/大小/内容哈希、411 未定义内核符号、284 编译告警与 `candidate-build` **100% 一致**（[rebuild-check.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/evidence/rebuild-check.log)） |
| 跨代零告警/零符号漂移 | **PASS** | `v26 / CCS1 / CCS2 / CCS5 / CCS6` 五代严格共享同一套 284 告警多重集与 411 未定义符号（[verify.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/evidence/verify.log)） |
| 精确补丁重建 | **PASS** | [ccs6-from-v26.patch](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/ccs6-from-v26.patch)（73 文件改 9）、[ccs6-from-ccs5.patch](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/ccs6-from-ccs5.patch)（73 文件改 3）均可 100% 字节级重建源码 |
| v26 旧版 16 项回归 | **PASS** | 与 `229` 日志字节一致（[legacy.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/evidence/legacy.log)） |
| CCS1–CCS5 双模式回归 (`-O2` + `ASan+UBSan`) | **PASS** | 全部通过：`new.log`、`order.log`、`boundary-*.log`（36864 用例）、`pending.log`、`forced.log`、`native.log`、`O2/ASAN_UBSAN.log`、`decode.log`、`sibling_tail.log`（1200 CCS + 48 RCS 真实汇编）、`resume_drain.log`、`e2e_driver_ccs5.log`（5 场景端到端） |
| **CCS6 新增 L3/MOCS 双模式单测与提取集成** | **PASS** | [l3mocs.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/evidence/l3mocs.log)：真实 Apple 32 项 `LNCFCMOCS` + 64 项 `GLOBAL_MOCS` + 23 项 `FORCEWAKE_RENDER` 静态审计 + `pub_slots=304/320` + 掩码精准差分 + 幂等遥测保留 + 32 项总线故障 + 13 项 `wbPopulated` 边界 + `0xB134` 防降级 + 4 类只读失配 + 提取真实 `xeRecExSnapshot`/`xeRecExFix` 顺序与 `0x7304=0x0A00` 验证（`-O2` 与 `ASan+UBSan -Wall -Wextra -Werror` 双过） |
| 离线配置校验与模拟安装/回滚 | **PASS** | [config.ccs6.plist](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/deploy/config.ccs6.plist) 相对 `config.ccs5.plist` 仅 1 字节差异（`CCS5 -> CCS6`），`plutil` 与 `ocvalidate` 与基线一致；[simulate.log](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/deploy/simulate.log) 完整模拟安装与回滚且保留 `v25/v26/CCS1/CCS2/CCS5` 全部 5 层回滚备份 |

---

## 4. 部署与验收指引（待用户审批后执行）

- **安装命令**（需用户明确批准后在终端执行）：
  ```bash
  sudo python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/deploy/deploy_ccs6.py install
  ```
- **一键回滚到 CCS5**：
  ```bash
  sudo python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/deploy/deploy_ccs6.py rollback
  ```
- **重启后验收命令**：
  ```bash
  python3 /Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/237-GPU复位后L3与MOCS缓存恢复修复-20261218/tools/verify_ccs6.py
  ```
  验证项：CCS6 UUID 加载、32 个遥测键（含全部 13 个 `xe-rec-l3mocs-*`）就绪；若后续再发生真机 GPU 复位，可在 IORegistry 直接看到 `xe-rec-l3mocs-restores >= 1`、`xe-rec-l3mocs-lncf-changed == xe-rec-l3mocs-lncf-verified`、`xe-rec-l3mocs-b060-pre = 0x00300030 -> wiped = 0 -> post = 0x00300030`、`xe-rec-l3mocs-b134-pre = 0xd0000020 -> wiped = 0 -> post = 0xd0000020`、`xe-rec-l3mocs-mismatch = 0`，且桌面 Finder / 终端拖动缩放保持丝滑无卡顿。
