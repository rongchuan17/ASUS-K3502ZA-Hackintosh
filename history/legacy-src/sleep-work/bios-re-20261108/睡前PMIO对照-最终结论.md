# 睡前 PMIO 对照最终结论（2026-11-09）

## 一句话结论

**macOS 与 Linux 提交 SLP_EN 前的两个 PMIO 差异——GPE 0x6F/0x72 和 PM1a_EN 的
RTC_EN——都已被联合轮排除：把两项都改成 Linux 值后 macOS 仍约 20 秒自动重启。
「睡前 PMIO 状态差异」不是根因，这组对照结束。**

## 实验链

1. 采样方案：NootedGreen 钩子 `-ngreenpmiosnap`，提交 SLP_EN 前采样
   SMI_EN/STS + GPE0_EN + PM1_EN/CNT 存 CMOS（跨复位持久）。
2. 负对照通过：Linux 重启 0x00 → macOS 正常重启 0x00 → macOS 睡眠 0x50，
   采样是睡眠失败轮的真实提交前状态。
3. 差异发现（macOS vs Linux 提交前）：

| 寄存器 | macOS 实测 | Linux | 结论 |
|---|---|---|---|
| SMI_EN | 0x80002033 | 0x80002033 | 一致 |
| SMI_STS | 0x4000 | 0x4000 | 一致 |
| PM1_CNT | 0x3401 | 0x3401 | 一致 |
| GPE0_EN[0x187C-7F] | 0x0000A200（GPE 0x69/0x6D/0x6F）| 0x00042200（GPE 0x69/0x6D/0x72）| 差异 |
| PM1a_EN | 0x0420（GBL_EN + RTC_EN）| 0x0020（只 GBL_EN）| 差异 |

4. 差异含义：GPE 0x72 = AWAC（ACPI000E Time and Alarm Device，RTC 闹钟）的
   `_PRW`；GPE 0x6F 在 DSDT 无显式 `_PRW`。RTC_EN 是传统 RTC 闹钟使能。
   两者都指向「RTC 闹钟 wake 配置」。
5. **联合轮（`-ngreenpmboth`，同时改 GPE 0x6F→0x72 + 清 RTC_EN）**：两项都
   匹配 Ubuntu，但 macOS 仍约 20 秒自动重启。

## 最终结论

- GPE 0x6F/0x72 差异：**非根因**（改对后仍失败）。
- PM1a_EN RTC_EN 差异：**非根因**（清掉后仍失败）。
- 方向 ②「睡前 PMIO 状态差异」：**排除**。

## 对整体根因的意义

至此，软件侧能查的 PMIO 层面已穷尽：
- PM1_CNT 写序列（两步 0x1401→0x3401）一致，SLP_TYP 恒为 5（S3）。
- SMM 不改 SLP_TYP（S3 回调链是状态码上报，非睡眠改写）。
- 睡前 PMIO 状态（SMI_EN/STS、GPE0_EN、PM1_EN）差异非根因。

剩余方向收敛为：
1. **PCH 硬件层**：S3 入口过渡期 SLP_S4# 短暂拉低，EC 轮询抓到（需逻辑分析仪
   抓 eSPI VW 波形定论）。
2. 非 PMIO 层面的更深差异（GPIO、PMC MMIO、EC 内部状态等），但此前已排除多项
   （PCI D-state、看门狗、WBINVD、NVS/FACS 等）。

## 当前 OC 状态

- boot-args：`-ngreenpmiosnap`（只采样），`-ngreenpmboth` 已撤。
- kext UUID：`8339A923-CCD7-3A22-B58E-F959432CF935`。
- 若结束全部诊断，可回退到日用基线（撤 `-ngreenpmiosnap`/`-ngreenwakemark`/
  `-asuswakearmcmos` 等，恢复已验签的基线 kext）。
