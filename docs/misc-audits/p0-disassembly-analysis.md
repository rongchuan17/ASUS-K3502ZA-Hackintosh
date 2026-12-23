# Step 1: AppleIntelTGLGraphics P0 故障路径反汇编与根因闭环证据

- 分析目标二进制：`04-原始工程快照/02-ChatGPT服务器工程/work/asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics`
- 核对源码树：`26-v9be系统级优化与验收-20261214/候选/kernel-v9be2/source/kern_gen11.cpp`
- 对照现场证据：`40-v9be2计算通道与重置复核-20261215/证据/reset.json`、`timeouts.csv`、`31-v9be2并发时序与热态复核-20261215/证据/postfault.json`、`41-v9be2跨队列等待复核-20261215/证据/csb.json`

## 一、P0-1 已证实：`xeRecResubmitPendingIfDropped()` 在正常重置翻页后重复提交 ELSP

### 1. 原生 `IGHardwareCommandStreamer5::processGPUReset()` (`0x3a396..0x3a539`) 行为
- `0x3a3c0..0x3a3c8`：读取 `slots[curBank][0]`（`cs + 0x30 + curBank*0x10`）。若为 `NULL`，直接跳转 `0x3a52b` 早退（原生漏重提 bug）。
- `0x3a3ce..0x3a502`：若 `slots[curBank][0] != NULL`，执行 `beginReset -> resetRing -> resubmitStampToRing -> updateRingTail -> 扫描 channel 环补交/跳标 -> ctx->0xc9 = 1 (FORCE_RESTORE) -> endReset`。
- `0x3a507..0x3a51a`：若 `cs + 0x1c3c != 0`（表示当前 bank 已提交未回完、需要翻页重提），执行 `currentBank = 1 - currentBank`（`0x3a511`）。
- `0x3a51e..0x3a526`：调用 `submitExecList(0x80)`，写 ELSP 并在 `0x3a87d` 将 `cs + 0x1c3c` 清 `0`。
  - **关键状态结果**：原生正常重提完成后，`currentBank` 已经翻为 `1 - oldBank`，`slots[currentBank][0] == NULL`，`slots[1 - currentBank][0] != NULL`（即刚被原生重提的上下文仍在旧 bank 槽中等待完成），且 `flag1c3c == 0`！

### 2. `v9be2` 的 `xeRecResubmitPendingIfDropped()` (`kern_gen11.cpp:17831..17882`) 判定缺陷
- 该函数在原生 `resetGraphicsEngine()`（`kern_gen11.cpp:17975`）和兄弟引擎 `processGPUReset`（`18017`）**之后**运行。
- 它只检查**重置后**的 `slots[cur][0] == NULL && slots[1-cur][0] != NULL && flag1c3c == 0`。
- 上述条件与原生正常翻页重提后的状态**完全重合**！
- **实机证据坐实**：
  - `40-v9be2.../证据/reset.json`（12:54:21 CCS 31 重置）：`own_before` 为 `bank=0, flag=1, occupied=[T,F,F,F]`；`own_after_orig` 为 `bank=1, flag=0, occupied=[T,F,F,F]`（原生已正常翻页重提），但 `own_extra_call: true`，`xeRecResubmitPendingIfDropped` 再次强置 `FORCE_RESTORE=1` 并调用 `submitExecList(0x80)` 对同一在途上下文重复写 ELSP。
  - `31-v9be2.../证据/postfault.json`（08:02 RCS 重置）：`xe-rec-resets = 1`，但 `xe-rec-pend-resubmits = 2`（同一轮重置对 RCS 和 CCS 均发生二次重复提交）。

### 3. 修复准则
- 仅在重置前快照满足 `preSlots[preBank][0] == NULL`（且不存在双槽同时为空）**且**重置后 `postBank == preBank` 时，才说明原生 `processGPUReset` 确实命中 `0x3a3c8` 早退，才允许补交 pending bank。正常翻页路径 100% 禁止二次提交。

---

## 二、P0-2 已证实：`GPURestartSkipped / no channel associated with stamp_idx 28` 与 WindowServer 死锁链

### 1. `IGAccelEventMachine::eventTimeout(int index)` (`0x15f22..0x1614c`) 与 `getActiveContexts` (`0x3a316`)
- `0x16030..0x16064`：调用 `sched->pause()` → `haltCommandStreamer(eng)` → `sched->getActiveContexts(eng, &first, &elapsed, &second)`。
- `IGHardwareCommandStreamer5::getActiveContexts` (`0x3a316`) **只检查** `slots[curBank][0]` 和 `slots[curBank][1]`：
  - 若 `slots[curBank][0] == NULL`（四槽全空，或待处理项在 `1 - curBank` / `waitQueue` / `workQueues` / 已丢失），`first = NULL, second = NULL`。
  - `eventTimeout` 在 `0x16071..0x1610b` 调用 `resumeCommandStreamer`、`sched->resume()`、`encodeDebugInfo(4)` 后**返回 `NULL`**。
  - 即使 `first != NULL`，若 `first->channel->index != index` 且 `elapsed < 5s`（`0x12a05f200` ns），同样返回 `NULL`（`encodeDebugInfo(5)`）。
- 当 `eventTimeout(28)` 返回 `NULL` 时，IOAF 打印 `no channel associated with stamp_idx 28 (type 2)`，无法进入 `IGAccelFIFOChannel::resetHardwareAndReplay()`（`0x4ca1e`）重置或提交完成信号，约每 2 秒重试一次（每次 `checkForProgress` 阻塞约 3.2 秒，合计约 5.2 秒周期），并在 `IOServiceTerminateThread` 执行 `IGAccelCommandQueue::commandQueueStop()` (`0x2f236`) → `finishEvent()` 时无限阻塞，拖死 `WindowServer` 主线程触发 watchdog。

### 2. 12:59 CCS 28 现场反演（`40-v9be2.../证据/timeouts.csv` + `41-v9be2.../证据/csb.json`）
- `timeouts.csv` 第 2–4 行显示：在 `seq=2 -> 3 -> 4` 期间，CCS 自身 `progress`（`cs+0x1c40`）从 `261,456 -> 261,462 -> 261,463` 推进，且 `bank` 从 `1 -> 0` 正常切换！
- 这证明 **12:59 时 CCS 硬件引擎并未整体卡死**，其他 CCS 通道仍在正常执行与完成；唯独 **通道 28 处于 `sent=24574, gpu=24573` 且四槽全空（`occupied=0000`）**。
- 反汇编确认通道 `submitted > returned` 但 `slots[curBank][0..1] == NULL` 的全部可能位置：
  1. **等待队列滞留（`cs + 0x3c0` 位 28，`cs + 0x1400 + 28*0x20`）**：`moveItemToWaitQueue` (`0x3c444`) 放入等待条目并登记到 `cs + 0x400 + waitIdx*0x40`。`evalWaitQueue` (`0x3b4ee`) 仅在 `schedDispatch`（`0x1c3c != 0` 且未被 `xeDequeueExecList` 拦截）时执行；若被等待的通道（如 `BCS 32`）未推进或错失 `notifyAsyncEngines`（`0x38800`）唤醒，或者被等待通道已被销毁/重置未推进序号，通道 28 将永久滞留在 `waitQueue`，`getActiveContexts` 永远看不到它。
  2. **工作队列滞留（`cs + 0x240`、`sched->channels[28]` 环 `0x4000 != 0x4048`）**：未提交或被 `0x8` 跳过、或因掩码/唤醒丢失滞留在通道环。
  3. **Pending Bank（`slots[1 - curBank][0]`）**：`getActiveContexts` 不读取 `1 - curBank`。
  4. **已从槽位提前退役但序号未写回（如 `CSB 0x18` 丢等待 / 共享域重置后 `HWS_PGA` 丢失 / 12:54 重置后的状态损坏）**：结合 `Lab1`（HWS_PGA 校验与补写）、`CCS40`（按 workItem 尾指针隔离重试预算）、`Wait39b`（重扫掩码防漏选）、`Cross41`（冻结原子交接）以及修复 `xeRecResubmitPendingIfDropped` 重复提交，覆盖了已知所有驱动侧丢任务/错提交路径。

---

## 三、P1 功耗与呈现路径代码定位（后续 Step 2–4 实测依据）

1. **`setGTFrequencyMMIO` 调用链**（`submitExecList` `0x3a6be..0x3a74d`，`csbProcessElementSwitch` `0x3c69a..0x3c74b`）：
   - 原生仅在 RCS（`eng == 0`）请求频率，`wrapSetGTFrequencyMMIO`（`kern_gen11.cpp:11677`）将其硬锁为 `pisoMhz = 1500`（full RP0）。
2. **`xeDequeueExecList` 单槽阻塞与 `xeRcsEvalWorkQueues` 空探针**（`kern_gen11.cpp:3421..3453` & `ASUSRcsPriSched.hpp`）：
   - 任意 `s0..s3` 非空即延后 `dequeueExecList`；`evalRcsWorkQueuesSingleEl` 仅当 `totalReadyBits == 0 && !anyThrottled` 返回 0，需核对 `xe-rcs-q-empty-probes` 与 `xe-async-defers` 的真实来源。
