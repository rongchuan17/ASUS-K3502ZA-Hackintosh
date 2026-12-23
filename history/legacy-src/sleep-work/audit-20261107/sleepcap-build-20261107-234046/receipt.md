# SleepCap 构建回执 — SLP_EN 时刻显示电源域捕获（`-ngreensleepcap`）

- 构建时间：2026-11-07 23:40
- 基于源码：`src/NootedGreen-pm-repair`（= 上一轮 `F1D38342` 的源码 + 本次新增 `-ngreensleepcap`）
- 本次改动：仅在 `kern_green.cpp` 新增 `-ngreensleepcap` 钩子（hook `_AcpiHwWritePm1Control`）。
  **纯只读捕获：只写 CMOS，不改任何平台寄存器**（区别于已回滚的 `-ngreenptsmark` 的 SMI/PM 预处理）。

| 项 | 值 |
|---|---|
| 模块 UUID | `B3B212F9-5484-3846-BB27-1541F2C8D16C` |
| Mach-O SHA256 | `77a8092131f3fbacf8fcdfa365a5bbc60e73a144e4efa751bdb7a9791e4d053c` |
| kext 路径 | `work/audit-20261107/sleepcap-build-20261107-234046/build/NootedGreen.kext` |

## 这个构建新增了什么

`-ngreensleepcap`：在写 SLP_EN 的那一刻（`_AcpiHwWritePm1Control` 的 bit13 置位时）：
- 写 `0x60 = 0x05`（**睡眠侧标记**，补上了之前缺失的「SLP_EN 确实写了」的当轮证据）；
- 把显示电源域状态抓进 CMOS `0x63..0x7E` + magic `0x7F=0x48`：
  - `0x45400` BIOS requester
  - `0x45404` DRIVER requester（关键：看 PG1 REQ/STATE）
  - `0x45408` KVMR / `0x4540C` DEBUG / `0x45410` CTL5
  - `0x45504` DC_STATE_EN
  - `0x46430` CHICKEN_DCPR_1

这样复位后读 `0x63..0x7E`，就能看到**平台复位前最后一刻显示电源域到底开没开**，直接解决
「`0x45404=0` 是 PG1 已关还是 MMIO 门控读回 0」的歧义。

## 与已有诊断的 CMOS 布局（互不冲突）

| CMOS | 用途 | 门控 |
|---|---|---|
| 0x50 | 事件环计数器 | `-ngreenpwelltrace` |
| 0x51..0x58 | 事件环（最近 8 个） | `-ngreenpwelltrace` |
| 0x5E/0x5F | sleepoff 释放前后 0x45404 低字节 | `-ngreengpusleepoff` |
| 0x60 | ACPI 标记（05=睡眠/06/07=唤醒） | `-ngreensleepcap` + `-ngreenwakemark` |
| 0x63..0x7E | 显示电源域捕获 | `-ngreensleepcap` |
| 0x7F | magic 0x48 | `-ngreensleepcap` |

## 判读（复位后）

- `0x60 = 0x05` → 当轮确实写了 SLP_EN，且从未恢复（入口失败实锤）；
- `0x7F = 0x48` → 捕获执行了，读 `0x63..0x7E`：
  - `0x45404` 的 **PG1 REQ(bit1)=1 且 STATE(bit0)=1** → 显示电源域还开着 → 根因坐实；
  - `0x45404 = 0`（PG1 REQ/STATE 都 0）→ 显示电源域已关（或 MMIO 门控）→ PG1 不是唯一原因，要换方向。

## 未安装

本构建未安装到 EFI，未重启。安装需单独授权：`sudo bash work/audit-20261107/install-sleepcap.sh`
