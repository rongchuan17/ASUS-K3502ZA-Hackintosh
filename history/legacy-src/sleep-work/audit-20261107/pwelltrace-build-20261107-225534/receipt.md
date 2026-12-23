# P0 构建回执 — 显示电源域调用顺序环（`-ngreenpwelltrace`）

- 构建时间：2026-11-07 22:55
- 基于源码：`src/NootedGreen-pm-repair`（当前状态 = 上一轮 `9F14C397` 的源码 + 本次新增 P0 环）
- 本次改动：仅在 `kern_gen11.cpp` 的 `asusGpuStage()` 前新增 `asusPmRing()`，并把
  `asusGpuStage()` 首行改为 `asusPmRing(stage);`。**纯新增诊断，不改变任何电源行为。**

| 项 | 值 |
|---|---|
| 模块 UUID | `F1D38342-D5C4-379F-861D-6AF9C8C95152` |
| Mach-O SHA256 | `d5620c54084db0150f6d8784a96e5587fcb35c77ba3584c293347b475cbd60cd` |
| kext 路径 | `work/audit-20261107/pwelltrace-build-20261107-225534/build/NootedGreen.kext` |
| 签名 | ad-hoc，`codesign --verify --strict` 通过 |

## 这个构建比上一轮多了什么

上一轮磁盘上的 `9F14C397` 已经包含：`-ngreenwakemark`（唤醒标记）、`-ngreengputrace`
（stage 字节）、`-ngreengpupm`（电源井捕获）、`-ngreengpusleepoff`（EnterSleep 末尾释放）、
`-ngreenfbdpms`（关 FBDPMS）。本次新增：

- `-ngreenpwelltrace`：把显示 PM / 电源井事件的**先后顺序**写进 CMOS 环。
  - `0x50` = 事件计数器低 8 位（单调递增）
  - `0x51..0x58` = 最近 8 个事件的编码（轮转，最旧先被覆盖）

事件编码复用现有 stage 编号：

| 码 | 含义 | 码 | 含义 |
|---|---|---|---|
| 0x10/11/12 | setFramebufferPowerState(0/1/2) | 0x30/31 | prepareToEnterSleep 进/返 |
| 0x20/21 | prepareToExitWake 进/返 | 0x40/41 | prepareToExitSleep 进/返 |
| 0x52/53 | disableDisplayEngine 进/返 | 0x70/71 | hwSetPowerWellStatePGE 使能/关闭 |
| 0x72/73 | PGE 调用完成 | | |

## 用途

回答设计文档 `16` 的 Q1：Apple 的 `prepareToEnterSleep` 拆掉显示后，**是谁在 10ms 内
重新请求了 PG1/PG2**（`0x5E=00 → 0x5F=0x0F` 之谜）。复位后读环，就能看到拆链（0x31）
之后紧跟的是 `setFramebufferPowerState(2)`（0x12）还是 `PGE enable`（0x70）还是别的。

## 门控互斥（重要）

`-ngreenpwelltrace` 与 `-ngreengputrace` / `-ngreengpupm` **互斥**（都写 0x50/0x51..）。
测试时只开 `-ngreenpwelltrace`（可同时开 `-ngreenwakemark` 回答 Q2、`-ngreenfbdpms`
控制 FBDPMS 开关），不要同时开 `-ngreengputrace`/`-ngreengpupm`。

## 复位后解码

```bash
cd /Users/a123456/Documents/ASUS-K3502ZA-睡眠问题
python3 - <<'PY'
import subprocess, re
out = subprocess.run(['ioreg','-l','-p','IOService'], capture_output=True, text=True).stdout
m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-f]+)"', out)
if not m: print("MISSING"); raise SystemExit
b = bytes.fromhex(m.group(1))
names = {0x10:'FBPS0',0x11:'FBPS1',0x12:'FBPS2',0x20:'ExitWake>',0x21:'ExitWake<',
         0x30:'EnterSleep>',0x31:'EnterSleep<',0x40:'ExitSleep>',0x41:'ExitSleep<',
         0x52:'disEng>',0x53:'disEng<',0x70:'PGE en>',0x71:'PGE dis>',0x72:'PGE en<',0x73:'PGE dis<'}
n = b[0x50]                      # 计数器低 8 位（本次 boot 内事件总数）
print("event count (mod 256) =", n)
print("--- last 8 events (oldest -> newest) ---")
for i in range(8):
    pos = 0x51 + ((n - 8 + i) & 7)   # 从最旧开始
    ev = b[pos]
    print(f"  {pos-0x51:02d}@0x{pos:02x}: 0x{ev:02x} {names.get(ev,'?')}")
print("ACPI wake marker 0x60 =", f"{b[0x60]:02x}",
      {0x05:'SLP_EN only',0x06:'LegacyWake (RESUMED)',0x07:'ExtendedWake (RESUMED)'}.get(b[0x60],'?'))
PY
```

判读：环里 `0x31`（EnterSleep 返回）之后出现的第一个事件，就是「谁重新请求了 PG1」。
若 `0x60=0x06/0x07`，说明 macOS 已经恢复（问题在 GPU resume）；若 `0x60=0x05`（本轮没
开 `-ngreenwakemark` 则是化石），说明从未恢复（入口/平台侧）。

## 未安装

本构建**没有安装到 EFI**，也没有重启。安装需单独授权（沿用既往 install 脚本流程：
挂载 EFI → 备份 → 替换 NootedGreen.kext → 改 boot-args → 校验 → 手动重启）。
