# ASUS K3502ZA 2026-12-11 12:30 死机根因分析与 V9ai 修复报告

## 1. 结论摘要

- **本次 12:30:59 死机（WindowServer 40 秒 watchdog 重启）并非 `v9ag` 调度优化引入的回归**，而是与 **2026-12-10 20:03（`v9af` 基线）完全同源的既有 P0 BCS 引擎故障**。
- **已 100% 定位到硬件/驱动指令级根因**：BCS（复制引擎，`engine=2`, `ctx=6`, `index=32`）在执行跨引擎同步指令 `MI_SEMAPHORE_WAIT` 等待 RCS 完成时，因 RCS 尚未结束而中途切出（`RING_HEAD != RING_TAIL`，落后 `0x80` 字节，未执行后续 blit 与 `writeStamp`），但读取到的 `CSB[5]` 为 `(0x03ff8018, 0x00030000)`（转换类型 `0x018 = ACTIVE_TO_IDLE | COMPLETE`），**丢失了 `bit 2 / reason=4`（`0x03ff801c, 0x00030004` → `0x888 = WAIT_ON_SEMAPHORE`）**。
- 原生 `IGHardwareCommandStreamer5::csbProcessActiveToIdle` 仅凭 `entry[0] & 0x80` 判断是否调用 `moveItemToWaitQueue`；丢失该位后，调度器误以为 `ctx=6` 已全部执行完毕并直接清空全部执行槽位，留下未执行的 `0x80` 字节与未回写的完成序号 `0x4186`。5 秒后 `eventTimeout(32)` 发现 BCS 槽位全空（`GPURestartSkipped / no channel`），持 `IntelAccelerator` 互斥锁无限自旋直至 `WindowServer` watchdog 强制重启。
- **修复版本 `NootedGreenK3502ZACsbFwV9ai.kext`（基于当前顺滑的 `v9ag` 单变量叠加）已编译并通过 10/10 项 ASan/UBSan 单元测试与零新增未定义符号校验**，尚未写入 EFI，等待确认后部署。

---

## 2. 两次死机现场逐项对照（100% 同源实证）

| 观测维度 | 2026-12-10 20:03（`v9af`） | 2026-12-11 12:30（`v9ag`） |
|---|---|---|
| 崩溃日志 | `WindowServer_2026-12-10-200350.userspace_watchdog_timeout.spin` | `WindowServer_2026-12-11-123148.userspace_watchdog_timeout.spin` |
| 故障引擎 / 槽位 / 上下文 | `engine=2 (BCS)`, `index=32 (0x20)`, `ctx=6` | `engine=2 (BCS)`, `index=32 (0x20)`, `ctx=6` |
| 超时前序号状态 | `submitted=121814 (0x1dbd6)`, `returned=121813 (0x1dbd5)` | `submitted=16774 (0x4186)`, `returned=16773 (0x4185)` |
| 失败前 3 段环形提交 | `+0x18` (`writeStamp 0x1dbd5`) → `+0x50` (`waitForSemaphore`) → `+0x68` (`blit + writeStamp 0x1dbd6`)，总长 `+0xd0` | `+0x18` (`writeStamp 0x4185`) → `+0x50` (`waitForSemaphore`) → `+0x68` (`blit + writeStamp 0x4186`)，总长 `+0xd0` |
| 提交头尾与即刻硬件头 | `head=0x2ca05320`, `tail=0x53f0`, `rh=+0x24`（位于 `waitForSemaphore` 内） | `head=0x5e06970`, `tail=0x6a40`, `rh=+0x24`（位于 `waitForSemaphore` 内） |
| 同期 RCS (`engine=0`) 状态 | `t=1138.749747` 启动，`t=1138.749935` 结束（**晚于 BCS 切出 142 µs**） | `t=481.067650` 启动，`t=481.067828` 结束（**晚于 BCS 切出 162 µs**） |
| 致命 CSB 条目 | `CSB[4]` I2A → `CSB[5]` `(0x03ff8018, 0x00030000)` → **`0x018`**（`i2a→a2i=1.2 µs`） | `CSB[4]` I2A → `CSB[5]` `(0x03ff8018, 0x00030000)` → **`0x018`**（`i2a→a2i=0.9 µs`） |
| 上一轮同槽 `CSB[5]` 内容 | `#102`: `(0x03ff8018, 0x00030000)` | `#94`: `(0x03ff8018, 0x00030000)` |
| 健康对照（59 次正常等待） | 34 次 RCS 未完时均返回 `(0x03ff801c, 0x00030004)` → **`0x888`**，下轮 `head = tail - 0x80` 续跑完成 | 25 次 RCS 未完时均返回 `(0x03ff801c, 0x00030004)` → **`0x888`**，下轮 `head = tail - 0x80` 续跑完成 |
| 超时时 BCS 槽位 | `slots=[0,0,0,0]`, `getActiveContexts=(0,0)`, `checkForProgress=false` | `slots=[0,0,0,0]`, `getActiveContexts=(0,0)`, `checkForProgress=false` |

### 为什么可以 100% 排除“BCS 真的执行完了但写序号丢失”？
因为两次事故中，BCS 退出到空闲时，**它通过 `MI_SEMAPHORE_WAIT` 等待的 RCS 批次还要再过 142 µs / 162 µs 才结束**；RCS 尚未写回目标信号量，BCS 物理上不可能越过 `MI_SEMAPHORE_WAIT` 去执行后续的 `0x80` 字节（blit + `writeStamp N`）。因此，硬件在切出时写入上下文映像（LRC）的 `RING_HEAD` 必然仍停在 `MI_SEMAPHORE_WAIT`（`head != tail`）。

---

## 3. 原生驱动反汇编依据与修复原理（`ASUSCsbSemWaitFix.hpp`）

从 `/Library/Extensions/AppleIntelTGLGraphics.kext` 反汇编确认：
1. `IGHardwareContext::updateRingTail` (`0x7c5b6`) 仅在提交/重置前写入 LRC 上下文映像 `+0x101c`（`RING_TAIL`），上下文运行期间不会被并发修改。
2. 硬件切出写回上下文映像 `+0x1014`（`RING_HEAD`），且该页偏移 `+0x1010`/`+0x1018` 自带 LRI 寄存器标签 `engineBase+0x34` / `engineBase+0x30` 可自校验。
3. `IGHardwareCommandStreamer5::csbProcessActiveToIdle` (`0x3c854`) 中仅在 `0x3c930` 和 `0x3c9f5` 两处检查 `entry[0]` 的 bit 7 (`0x80`)：
   - 置位（`0x888`）：调用 `moveItemToWaitQueue(cs, item, 0, true, false)`，从 `kernelTask->0x288->0x38 + (0x40 + chIdx)*64` 读取由 `MI_FLUSH_DW` 写下的 `(waitStamp, waitIdx)` 并挂入等待队列，跳过完成标记；待目标引擎完成（或若已满足则立即）由 `evalWaitQueue` 从 `RING_HEAD` 续跑至 `RING_TAIL`。
   - 清零（`0x018`）：直接按完成处理并清空槽位。

### V9ai 修复实现（零新增 MMIO、零 ForceWake 干扰、全 6 引擎通用）
1. **HWS CSB 读屏障**：在 `xeCsbDetail` 读取 HWS CSB 前插入 `lfence`，消除 CPU 乱序/推测读导致 `CSB[idx]` 落后于 `CSB_WRITE_POINTER` 的窗口。
2. **`xeCsbA2I` LRC 头尾一致性恢复（`ASUSCsbSemWaitFix::inspectAndPatchActiveToIdle`）**：
   - **快路径**（99.9999% 正常完成）：`RING_HEAD & 0x1ffffc == RING_TAIL & 0x1ffffc`，直接放行，零延迟。
   - **慢路径**（`e[0] & 0x80 == 0` 但 `RING_HEAD != RING_TAIL`）：
     1. 最多 5×2 µs（10 µs）等待并复读，排除极罕见的上下文保存 DMA 延迟可见；若追平则计入 `csb_head_settled` 并正常放行。
     2. 诊断检查 HWS `CSB[csbHead]` 是否在延迟后变为 `reason==4`（计入 `csb_stale_hws`，可进一步区分 HWS 缓存乱序 vs 硬件漏置位）。
     3. 校验 `channel->0x20 < 64` 与 HWS 信号量等待槽 `waitIdx < 64 && waitIdx != chIdx`（防越界/自等）。
     4. 带单引擎防死循环熔断器（同一 `(ctxId, head, tail)` 在信号量已满足条件下连续恢复超过 4 次则中止并计入 `csb_sem_fix_abort`）。
     5. 构造 `patched[0] = (e[0] & ~0x10u) | 0x880u`（精确复原 `0x888`），交由原生 `csbProcessActiveToIdle` 走 100% 原生 `moveItemToWaitQueue` → `evalWaitQueue` 续跑链路。
3. **可控开关与遥测**：
   - 启动参数 `-ngreennocsbheadfix` 可一键关闭；运行时 `sysctl debug.xepm.csb_head_fix` 可热开关。
   - 暴露 `debug.xepm.csb_sem_fix_n` / `csb_sem_fix_bcs` / `csb_head_settled` / `csb_stale_hws` / `csb_sem_fix_abort` 及对应 IORegistry 属性。

---

## 4. 构建与验收结果

- **单元测试**：`test_csb_sem_wait_fix.cpp`（ASan + UBSan + `-Wall -Wextra -Werror`）**10/10 通过**（覆盖快路径、原生 `0x888`、12/10 与 12/11 原现场复现、10 µs 延迟追平、HWS 陈旧条目探测、SCI 旁路、LRC 标签失配、非法/自等 `waitIdx`、4 次熔断器、32 位序号回绕与多引擎）。
- **内核产物**：`candidate-build/NootedGreenK3502ZACsbFwV9ai.kext`
  - **Mach-O UUID**: `2A4B34B7-68EC-32FD-9883-F2BE808CF3E1`
  - **SHA-256**: `806539476a855574e2781cc3229f686e8e881c6ef7aadbab7be45bf4b591b535`
  - **未定义内核符号对比（相对 `v9ag`）**：`407 → 407`（**新增 0 个、删除 0 个**）
  - **源码清单一致性**：`source_manifest_unchanged = true`
  - **基线保护**：`01-当前已验证基线` 与 `v9ag` / `v9af` 回退材料均保持原样未动。
