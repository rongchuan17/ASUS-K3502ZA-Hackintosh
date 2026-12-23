# S3 回调链追踪结论：SLP_TYP 未被改写（2026-11-09 续）

## 一句话结论

**追查 S3 回调链到底后，确认 `6AFD2B77` 不是 S3 保存协议，而是 `EFI_SMM_STATUS_CODE_PROTOCOL`（SMM 状态码上报）。整个 S3「回调」只是打日志（POST code），不碰 PM1_CNT，不改 SLP_TYP。SLP_TYP 从头到尾都是 5（S3）。「SMM 把 S3 改成 S4/S5」这条假设被证伪。**

## 关键修正

| 项 | 之前的假设 | 本次实锤 |
|---|---|---|
| `6AFD2B77-98C1-4ACD-A6F9-8A9439DE0FB1` | EFI_ACPI_S3_SAVE_PROTOCOL | **EFI_SMM_STATUS_CODE_PROTOCOL**（`gEfiSmmStatusCodeProtocolGuid`，MdePkg `SmmStatusCode.h`）|
| SleepSmi `0x17C8` 调用的函数 | S3Save（保存状态） | **ReportStatusCode**（状态码上报，参数 edx=1=EFI_PROGRESS_CODE, r8d=0x3078000=Value）|
| PchSmiDispatcher `0x69b8` | S3 回调分派 | 同样 Locate `EFI_SMM_STATUS_CODE_PROTOCOL` → ReportStatusCode（Value=0x3078001）|

真正的 `EFI_S3_SAVE_STATE_PROTOCOL` GUID 是 `E857CAF6-C046-45DC-BE3F-EE0765FBA887`，`S3SaveStateDxe`/`SmmS3SaveState` 都不含 `6AFD2B77`，反证其非 S3 保存。

## PchSmiDispatcher 睡眠提交函数（RVA 0x2484）真实流程（已修正 call 目标为 RVA）

```
0x254E: out 0x1800, 0x4000         ; 清 PM1a_STS WAK_STS
0x255D: call 0x2A80                ; Notify（事件）
0x2569: call 0x3C0C                ; 辅助
0x2579: in  eax, dx                ; ★ 读 PM1_CNT(0x1804) → ebx = 0x3401 (SLP_TYP=5)
0x2585: cmp ecx, 0x1400            ; SLP_TYP==5 ?
0x258B: jne 0x25A3                 ; 非 S3 则跳过
0x258D: mov edx, 0x3078001
0x2592: call 0x69B8                ; ReportStatusCode(EFI_PROGRESS_CODE, 0x3078001)
0x259E: call 0x11A0                ; WBINVD（刷缓存）
0x25BC: call [rax+0xA8]            ; 回调
0x25C9: bts  ebx, 0xD              ; ebx |= SLP_EN
0x25D3: out  dx, eax               ; ★ 32 位 outl 写回 0x1804 = 0x3401 (SLP_TYP=5)
```

**结论：读到的 SLP_TYP=5，写回的也是 SLP_TYP=5。第二次读（0x2579）发生在回调之前，且 ebx 是 callee-saved 寄存器，回调不会改它。**

## SleepSmi S3 处理器（RVA 0x1528）

```
0x1528: S3 handler
0x152C: call 0x17C8   ; ReportStatusCode(EFI_PROGRESS_CODE, 0x3078000)
0x1531: ret 0         ; 直接返回，不写任何 PM 寄存器
```

SleepSmi 自身的 in/out 只有 0x1808（PM1_STS 读）和 0x1546（S5 handler 的 out 0x186c），**从不写 0x1804**。

## 生产者（SmmStatusCode）确认

含 `6AFD2B77` 的原始模块（MZ@0x49AB2C，FFS GUID `AFF347CA-AEA4-4447-968A-E6FE751C24C7`）内含 EFI 错误码字符串表 + SMM 协议 GUID 表 + `DEBUG BUFFER OVERFLOW` 串，且 in/out 只有 `out 0x80, al`（**POST code 诊断口**），是典型的 **SmmStatusCode / ReportStatusCode** 模块，不写 PM1_CNT。

## 对根因的意义

- **「SMM 把 SLP_TYP 从 5 改成 6/7」这条假设 → 证伪。** 读写都是 5。
- macOS 的 16 位 `outw(0x1804,0x3401)` 与 SMM 的 32 位 `outl(0x1804,0x3401)` 值一致（SLP_TYP=5、SLP_EN=1），差异只在「多写了 0x1806-0x1807（PM1b/保留，FADT 里 PM1b=0）」两个保留字节，写 0 无害。
- 因此 SLP_S4# 额外拉低**不是 SLP_TYP 被改写**，剩余方向收敛为：
  1. **PCH 硬件层**：S3 入口过渡期 SLP_S4# 短暂拉低，EC 轮询抓到（需逻辑分析仪定论）；
  2. **睡前平台状态差异**（用户提示「同一条指令面对不同睡前状态」）：macOS 与 Linux 在写 SLP_EN 前的某个 PM/GPIO/GPIO 状态不同，导致 PCH 进入 S3 时额外断言 SLP_S4#；
  3. S3 保存态（S3SaveStateDxe/SmmS3SaveState）——但它们是「保存供 resume」，理论上不写 PM1_CNT。

## 待办（若要继续）

- 静态侧已基本穷尽：PM1 写路径、SMM 睡眠提交、S3 回调链（实为状态码）都查清，SLP_TYP 恒为 5。
- 若要进一步定位「睡前状态差异」，需在 macOS/Linux 睡眠前 dump 全量 PM/ACPI/GPIO 寄存器做 diff（可复用 RR_M/WR_M 或 /dev/mem）。
- 硬件波形（eSPI VW 抓 SLP_S3#/SLP_S4# 时序）仍是最终定论手段。
