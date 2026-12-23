# Linux 同机 PMIO/EC 对照结果与 EC-GPE 假设（2026-11-06）

采集包：`asus-ec-trace-20261106-121437Z---deep-sleep.tar`
（`capture_exit=0 cleanup_failed=0`，deep S3 进入并成功返回，boot_id 不变）。

## 1. 睡前 PMIO 关键值（Linux）

`/dev/port` 0x1800–0x187F 原始快照 + `acpi_os_write_port` 探针：

| 寄存器 | 睡前/睡后 | 说明 |
|---|---|---|
| PM1_STS 0x1800 | 0x0000 → 0x0001 | 唤醒后状态 |
| PM1_EN 0x1802 | 0x0020 → 0x0100 | 睡前 bit5；唤醒后 PWRBTN_EN(bit8) |
| PM1_CNT 0x1804 | SLP_TYP=5, SLP_EN | 0x1401 → 0x3401；与本机 `_S3={5,0,0,0}` 一致 |
| SMI_EN 0x1830 | 0x33 → 0x23 | `_PTS`/LPTS 置 SLP_SMI_EN(bit4)，`_WAK`/LWAK 清 |
| SMI_STS 0x1834 | 0x10 | 清 SLP_SMI_STS |
| GPE0_EN 0x187C–0x187E | **0x46 / 0x62 / 0x0C** | 最终 wake mask |
| WDT 0x1854 | 0x0000203B | EN=0，TOV=59（timeout 60s），STS=0 |

GPE0_EN 掩码解码：

```
0x187C = 0x46 -> GPE 0x61, 0x62, 0x66
0x187D = 0x62 -> GPE 0x69, 0x6D, 0x6E  ← 含 EC GPE 0x6E
0x187E = 0x0C -> GPE 0x72, 0x73
```

`_PTS` → LPTS → `0x1834=0x10`、`0x1830=0x33`；
GPE0 先被 `AcpiHwDisableAllGpes` 清 0，再按 wake mask 重新使能；
`acpi_enter_sleep_state state=3` 后才写 PM1_CNT。
`_WAK` 后 `0x1830=0x23`（清 SLP_SMI_EN），GPE0 再按 0x46/0x62/0x0C 恢复。

## 2. 与 macOS 的差异

macOS 当前 IOACPIPlane 的 wake GPE 声明：

- GPE 0x69（105）：大量设备
- GPE 0x6D（109）：XHCI/LAN 等
- GPE 0x6F（111）：2 个设备
- **GPE 0x6E（110）：没有任何 `acpi-wake-gpe` 声明；EC0 无 `_PRW`**

Linux 的最终 wake mask **包含 0x6E**，macOS 不包含。
这不是“EC 驱动没工作”：EC0 的运行时 SCI（`_GPE=0x6E`）在 macOS 正常
（电池/温度/风扇读取都走它），但**唤醒掩码里没有它**。

Linux 的 `/proc/acpi/wakeup` 也没有列出 EC0（因为它没有 `_PRW`），
但 Linux `acpi_ec` 驱动仍把 0x6E 标记/使能为 wake GPE；这就是
“驱动应注册而 macOS 未注册”的具体一项。

## 3. 为什么这能解释 3.92 秒冷复位

- EC 负责电源键/键盘/盖子的 SCI；S3 内它需要自己的 GPE 仍被使能，
  才能完成“睡眠状态确认/唤醒事件”这一侧的状态机。
- Linux 的 0x62 掩码把 0x6E 留在硬件里，EC 的 S3 状态机正常；
- macOS 的掩码没有 0x6E，EC 侧等不到它期望的 GPE/状态转换，
  数秒后按“软件发起关机”断电（SMC cause 5），
  `GEN_PMCON_A` bit21 MEM_SR 清零，表现为冷复位/断电。
- 这与“无闹钟也 3.92 秒复位”“RTC 闹钟 +1.8 秒仍复位”“WDT EN=0/STS=0”
  全部一致：复位由 EC/固件侧状态机触发，不是唤醒闹钟或 PCH WDT。

## 4. 修复候选：给 EC0 补 `_PRW`（不写 EC）

新增一个最小 SSDT：

```asl
DefinitionBlock ("", "SSDT", 2, "OC", "ECPRW", 0x00000000)
{
    External (_SB_.PC00.LPCB.EC0, DeviceObj)
    Scope (_SB_.PC00.LPCB.EC0)
    {
        Name (_PRW, Package (0x02) { 0x6E, 0x03 })
    }
}
```

- 0x6E：EC 的 GPE；
- 0x03：可从 S3 唤醒；
- 不改 DSDT、不写 EC、不 patch AppleACPIEC；
- macOS `updateWakeDevices`/`_PRW` 枚举应把 0x6E 加入 wake mask，
  `ioreg` 应出现 EC0 的 `acpi-wake-gpe=110`。

离线产物：`ec-prw-ssdt/SSDT-EC-PRW.aml`（93 字节，0 errors）。

## 5. 验证与回退

安装后普通启动先核对：

```bash
ioreg -p IOACPIPlane -n EC0 -r -l | grep -E 'acpi-wake|_GPE'
```

期望出现 `acpi-wake-gpe = 110`。然后一次睡眠测试：

- 若不再 3.92 秒复位、能保持睡眠/电源键可唤醒 → 根因命中；
- 若仍 3.92 秒复位 → EC-GPE 不是充分条件，回到 EC 状态机/TCSS；
- 若启动异常 → 删除 `SSDT-EC-PRW.aml` 与 config `ACPI/Add` 条目回退。

边界：`_PRW` 只是让 ACPI 把 0x6E 当 wake GPE，不等于写 EC；
不改变 EC 运行时协议，也不改变 `_PTS`/LPTS。

## 6. 其他观察（不作为根因）

- EC io 睡前/睡后 10 个字节变化：0xC5 0x20→0x80、0xE8 0xDF→0xFE、
  0xFA 0x2A→0x49；0xE9 保持 0x02（本次 Linux 睡后不是 0x03）。
- ECW2+0x3A（CD58）0x02→0xE7，+0x3B 0x00→0xDB，+0x38 0x04→0x05；
  这是 `_WAK`/OEMW 命令缓冲区残留，不是稳定的“睡眠成功标志”。
- WDT 在 Linux 是 EN=0、TOV=59、STS=0；与 macOS 一样未使能，
  进一步排除 PCH WDT。
- PM1_EN 在 Linux 睡前没有 RTC_EN/PWRBTN_EN 写入；唤醒靠 GPE/EC，
  不是 PM1 固定事件。这也说明“RTC_EN 未置”不是 4 秒复位的必要条件。
