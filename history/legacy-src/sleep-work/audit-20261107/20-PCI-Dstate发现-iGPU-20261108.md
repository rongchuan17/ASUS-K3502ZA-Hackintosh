# PCI D-state 捕获发现：iGPU 停在 D0（2026-11-08）

> ⛔ **最终结论（2026-11-08 下午）：PCI 设备 D-state 不是根因，本方向已排除。**
> 逐级测试：① 强制 iGPU D3 → 仍复位；② 强制一批 bus0 设备 D3 → 仍复位；
> ③ 递归枚举所有 PCI 设备（含多函数 function1-7、二级总线 NVMe 02:00.0）全降 D3
> → **仍 ~20s 复位**。故「设备没降到 D3」不是根因。
> 结合 GEN_PMCON_A 的 PWR_FLR/SUS_PWR_FLR/HOST_RST_STS/GBL_RST_STS 全 0（无错误位）
> + SMC cause 5（软件关机），复位是 EC/SMC 固件在 S3 里数秒后**主动干净关机**，落到
> **固件/SMM 层**。剩余方向见 `00-总表` §4.3（唤醒向量、固件/SMM、NVS 覆盖）。

> 这是设备 D-state 方向的**第一个有效数据**。用 `-ngreensleepcap` 在写 SLP_EN 那一刻
> 遍历 bus 0 的 PCI 设备、读每个设备的 PMCSR D-state，复位后读回。

## 1. 捕获结果（复位前最后一刻）

| 设备 | D-state | 判定 |
|---|---|---|
| **0x02.0 VGA (iGPU)** | **D0（醒）** | ⚠️ 集成显卡没进 D3 |
| 0x04.0 Signal proc | D0 | ⚠️ |
| 0x06.0 / 0x07.0 PEG（PCIe 根端口） | D0 | ⚠️ |
| 0x08.0 / 0x0a.0 | D0 | ⚠️ |
| 0x16.0 MEI | D0 | ⚠️ |
| 0x0d.0 / 0x14.0 USB (XHCI) | D3（关） | ✓ |
| 0x15.0 I2C | D3 | ✓ |
| 0x19.0 | D3 | ✓ |
| 0x00.0 Host bridge / 0x1f.0 LPC | no-PM | 无 PM 能力，正常 |

## 2. 核心发现

**iGPU（NootedGreen 驱动的集成显卡）在睡眠时停在 D0（PCI 设备电源态），没有降到 D3。**

这与之前「显示电源域 PG1 已关」不矛盾，而是**收窄纠正**了「GPU 方向已排除」的结论：

- PG1（显示电源域）关掉 = 显示引擎内部的电源域断电；
- 但 iGPU **这个 PCI 设备本身**仍停在 D0（NootedGreen 的睡眠路径没写 PMCSR 把设备降到 D3）。

芯片组进 S3 前要求各 PCI 设备降到 D3；iGPU 卡在 D0 是最可能的拦路虎，且与
「EC/SMC 在 SLP_EN 后数秒软件关机（cause 5）」画像一致。

## 3. 待确认（Linux 对照）

- Linux 的 i915 驱动在 suspend 时会把 iGPU 降到 D3（runtime PM + suspend）。
- 待用户在 Linux 跑 `asus-pci-dstate.sh`（OC 盘上）拿 `lspci -nn` 做设备名映射，
  并确认 Linux 睡眠时 iGPU 是 D3。
- 若确认「macOS iGPU 停 D0、Linux 降到 D3」→ 根因 = NootedGreen 缺 iGPU 的 PCI D3
  睡眠转换，修复方向明确（在睡眠入口把 iGPU 设备写 PMCSR 降到 D3，唤醒时恢复 D0）。

## 4. 已知局限

- 只抓了 bus 0 function 0；多函数设备（如 0x1f.3 HDEF 音频）和根端口后方的设备
  （NVMe/WiFi 在 secondary bus）**未覆盖**，后续可扩。
- 0x0e.0（RAID/NVMe）、0x1c.0（根端口）显示 absent，可能是本机布局把它们放在
  secondary bus，也可能是读法问题，待 Linux `lspci` 对照厘清。
- `0x60=0x00` 是「卡 -v 中间启动的 probe 清了标记」，D-state 数据本身有效（`0x7F=0x49`）。

## 5. 文件索引

- 捕获实现：`src/NootedGreen-pm-repair/kern_green.cpp`（`asusPciRead32`/`asusPciDState`/`asusPciDStateCapture`）
- 解码：`work/audit-20261107/decode-pcidstate.py`
- kext：`004E1AF7-3A04-38AA-87C3-33BF1C2BB38D`
- Linux 对照脚本：`/Volumes/OC/asus-pci-dstate.sh`
