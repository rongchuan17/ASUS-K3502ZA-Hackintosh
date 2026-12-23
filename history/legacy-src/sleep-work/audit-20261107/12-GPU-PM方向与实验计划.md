# GPU 侧 PM 方向与实验计划（2026-11-07 晚）

## 1. 为什么锁定 GPU

- 已证明复位发生在 **SLP_EN 之后**（内核标记 `02 → 05`）；
- 把 PM1_EN / GPE0_EN / SMI_STS 改成 Linux 状态后仍复位；
- 无加速 / 无头对照都被 `.Display_boot`（IONDRVFramebuffer）阻睡，无法排除 GPU；
- 上游 NootedGreen 作者的 XPS 也存在同样的系统睡眠失败。

## 2. NootedGreen 里与睡眠/电源相关的可疑点

| # | 代码 | 风险 |
|---|---|---|
| A | `hwSetPowerWellStatePGE`（ADL-P 分支）直接写 `0x45400` REQ 位，**跳过 STATE 轮询** | 睡眠前显示电源域可能没有真正关闭 |
| B | `DC_STATE_EN`（`0x45504`）相关 hack 已全部 passthrough | DMC 的 DC5/DC6 可能与 S3 冲突 |
| C | `prepareToEnterSleep` / `prepareToExitWake` 强制 `0x49e0 = 4` | 可能在电源域未就绪时强行改状态 |
| D | `SafeForceWake` / RC6FW 自定义实现 | 睡眠前 forcewake 可能未释放 |

## 3. 实验顺序（先诊断，后改动）

### 实验 1（只读）：捕获 S3 前的电源域状态

在 `prepareToEnterSleep` 调用原函数之后，读取并写入 CMOS 空闲字节：

```
0x63-0x66  HSW_PWR_WELL_CTL1 (0x45400)
0x67-0x6A  HSW_PWR_WELL_CTL2 (0x45404)
0x6B-0x6E  DC_STATE_EN       (0x45504)
0x6F-0x72  forcewake/RC6 相关（如可安全读取）
```

睡眠复位后由只读 probe 读出，判断：

- CTL1 的 REQ 位（0xAA）是否仍为 1；
- STATE 位（0x55）是否已清；
- DC_STATE_EN 是否非 0。

如果显示电源域在 S3 前仍开启 → 实验 2。

### 实验 2：睡眠前强制关闭显示电源域

在 `prepareToEnterSleep` 末尾（gated boot-arg）：

```
writeReg32(0x45400, ctl1 & ~0xAA);   // clear all REQ bits
短超时轮询 STATE 位（0x55），失败只记录，不阻塞
```

然后睡眠测试：

- 若 S3 正常 → 显示电源域是根因；
- 若仍复位 → 不是电源域，转实验 3/4。

### 实验 3：阻止 DC_STATE_EN 非零写入（恢复 V103）

只对 ADL-P DMC 生效，gated boot-arg；测试 S3。

### 实验 4：去掉 `0x49e0 = 4` 的强制写

只调用原函数、不强制状态；测试 S3（可能影响唤醒显示）。

## 4. 实施方式

- 全部改动放在 NootedGreen，**boot-arg 门控**（例如 `-ngreengpupm`），
  不影响当前日常使用；
- 每轮只改一个变量；
- 安装前备份 kext/config，写收据；
- 睡眠测试每次单独同意。

## 5. 实验 1 结果（2026-11-07 19:23）

NootedGreen `65ED8882`（`-ngreengpupm`）捕获：

```
CTL1       = 0x401   REQ=0x00 STATE=0x01  ← PG1 仍然开着
CTL2       = 0xc03   REQ=0x02 STATE=0x01
CTL3_BIOS  = 0x40000000
CTL4_DEBUG = 0x401   REQ=0x00 STATE=0x01
CTL5_KVMR  = 0x0
DC_STATE   = 0x0
```

**结论：睡眠入口的最后阶段，显示电源域 PG1 的 STATE 仍为 1（电源仍在），
而驱动 REQ 已清。** 没有任何 BIOS/DEBUG/KVMR 请求位保持它；是硬件状态没有掉。

## 6. 实验 2 结果（2026-11-07 19:27，`-ngreenfbdpms`）

关闭 XE-FBDPMS 工作区、恢复 Apple 原始 `setFramebufferPowerState` 后：

- **没有** `Entering Sleep` 记录；
- 键盘灯亮、Caps Lock 有反应、电源灯常亮、屏幕不亮；
- 最后强制关机；下一次启动卡 `-v`，再次强制关机后正常。

说明：原始 TGL 路径的 `hwSetPowerWellStatePGE` 会**轮询 STATE 等待 ACK**，
在 ADL-P 上永远等不到（V183 注释已写明），于是**挂起/空转**，睡眠根本进不去。
V183 的直写路径跳过等待，但也因此让 PG1 保持开启。

**两条路径都说明同一件事：ADL-P 的显示电源域 PG1 没有被正确关闭。**

## 7. 下一步（GPU 方向的核心任务）

需要按 ADL-P 的正确机制关闭显示电源域，而不是简单写 CTL1 REQ：

1. 对照 Linux i915 在 ADL-P 上的 power well disable 流程
   （HSW_PWR_WELL_CTL 的 REQ/STATE + PCODE/DC 交互）；
2. 在 `hwSetPowerWellStatePGE` 的 disable 路径实现正确的等待/ACK；
3. 或在 `prepareToExitSleep` 结束时用 PCODE 请求关闭 PG1/PG2；
4. 目标是：睡眠入口时 `CTL1 STATE=0`，然后 S3 才有机会成功。

这是真正的驱动工程，不是参数轮换。

## 8. 边界

- 这些是 GPU 驱动侧实验，不是已证明的修复；
- 若实验 2 成功，还需要验证正常唤醒后显示/亮度/光标是否可用；
- 若全部失败，结论是平台/固件侧，GPU 方向到此为止。
