# EC 研究综合与 fECSupportsDeepSleep 重新测试方案（2026-11-08）

> ⛔ **EC 方向整体已证伪（2026-11-08）。**
> 两条 EC 假设都做了决定性测试并排除：
> 1. **fECSupportsDeepSleep=0**：OpenCore 早期补丁置 1（deep 路径，GPE0_EN 从 0xa200 → 0），仍复位；
> 2. **EC probe 失败 / vendor 写缺失**：强制 `0x173=1`（CommandCount 2→12，EC 睡眠路径真执行），仍复位。
> 详见 `19-EC-probe根因与验证补丁-20261108.md`。EC 不是根因。
> ACPI NVS 也已排除（11-08 Linux deep S3 + `acpi_sleep=nonvs` 实测正常，见 `00-总表` §4.2/§5）。
> 剩余方向：**设备 D-state**（最强）、唤醒向量/FACS、固件/SMM。

> 本文把 `work/linux-ec-对照/`、`work/ec-deepsleep-v2-20261105/`、
> `work/s3-exit-audit-20261105/` 里关于 EC 的全部研究收敛到一处，
> 并指出**当前最强的、且被「补丁应用时机」掩盖掉的候选**。

---

## 1. EC 研究已确认的事实（按可信度）

### 1.1 EC 协议（已确认）
- EC0 用共享内存 **ECW1/ECW2 + CMD1/ESEM**，不是单纯标准 0x62/0x66 端口。
- 物理窗口 `0xFE0D0000`，192 KiB；ECW1=+0x380，ECW2=+0x700，ECW3=+0xCF0。
- 读协议 RR_M：CDT1/2 写地址 → CMD1=0x80 → ESEM=0x0F → 轮询 CMD1 清零。
- 写协议 WR_M：CDT1/2 写地址 → CDT3 写值 → CMD1=0x81 → ESEM=0x0F → 轮询完成。

### 1.2 Linux 成功 S3 的 EC 行为（已确认，权重最高）
- **Linux 在进入 S3 之前对 EC 是零写操作**（deep-S3 跟踪：sleep_request 到
  machine_suspend 结束，ACPI SystemMemory 探针记录 0 次 EC 窗口写）。
- 77 次 ECW 写全部在 **machine_suspend 返回之后**（即恢复阶段 _WAK→OEMW）。
- Linux 的 `acpi_ec` 只做「interrupt blocked → event blocked → EC stopped」，
  这是标准 ACPI EC suspend，**不写任何 ASUS vendor 寄存器（0x10/0x14/0x16/0x68）**。
- 结论：EC 是通过硬件 SLP_S3# 信号进入 S3 的，不需要 OS 发特定 vendor 命令。

### 1.3 已被降级/证伪的 EC 字段
| 字段 | 早先判断 | 最终结论 |
|---|---|---|
| ECW1+0x0d | 睡眠标志 0x05 | **证伪**（计数器类，四份各不相同）|
| ECW2+0x3A (CD58) | 睡眠状态 0x02→0x03 | **降级为未证实**（与开机约 3 分钟 uptime 相关，非睡眠）|
| 标准端口 0xE9 | 睡眠标志 0x03 | **不一致**（0x03→0x00 与 0x02→0x03 两轮矛盾）|
| ECW1+0x6C (F0CS) | 风扇停 0x00 | 结果性状态，非根因 |

### 1.4 AppleACPIEC 睡眠路径（已确认，但从未真正执行）
```
AppleACPIEC::handleSystemStateTransition(0xE0000280)  ← SystemWillSleep
  └ gatedHandleSystemStateTransition
       ecWrite(0x14, 0, 2)   wake timer clear
       ecWrite(0x6C, 0, 4)
       ecWrite(0x70, 0, 4)
       ecWrite(0x10, 3, 1)   EC S_STATE = 3
       ecRead(0x60)
```
- 该路径**从未派发**：`handleSystemStateTransition` 入口 `testb $1, 0x173(%rdi)`
  失败（EC probe 时 CommandCount=2 < 5，`0x173 bit0=0`）。
- v1/v2/v3「跳过 EC 写」实验全是空操作（v1/v2 钩错函数，v3 路径根本不派发）。

---

## 2. 最强候选：fECSupportsDeepSleep = 0（SMCGeneration=2）

### 2.1 链路（已确认的静态事实）
```
SMC "Generation" 值
  └ smcReadyNotifierHandler:  cmp eax, 3   ← Generation >= 3 才置位
       └ fECSupportsDeepSleep = 1  ([r14+0x1dc])
            └ AppleACPIEventController::systemWillSleep 第三参数 = deep
                 └ 固定事件/GPE 唤醒使能配置（deep 模式）
```
- 本机 SMCGeneration=2 < 3 → **fECSupportsDeepSleep = 0** → 走**浅 EC 睡眠**。
- 这是唯一把「EC + 唤醒源配置 + SMCGeneration=2」串起来、且和 Linux 成功
  （Linux 无此概念，走它自己的完整睡眠）形成对比的自洽解释。

### 2.2 关键：之前的补丁测试是「无效的」——应用时机太晚

`work/ec-deepsleep-v2-20261105/` 的补丁把 `smcReadyNotifierHandler` 里的
`cmp eax, 3` 改成 `cmp eax, 1`（Generation>=1 就置 fECSupportsDeepSleep）。

但补丁写在 **NootedGreen**（GPU kext）里，而：
- `smcReadyNotifierHandler` 在 **AppleACPIPlatform**（核心平台 kext）的 SMC ready
  回调里执行；
- 平台 kext（AppleACPIPlatform）**先于** GPU kext（NootedGreen）加载；
- 所以 SMC ready 回调**早于** NootedGreen 补丁生效 → 补丁改的是「已经执行完」的指令。

v2 文档自己承认：「applied 证明精确指令修改成功」但「**callback execution unverified**」
「没有直接观测 fECSupportsDeepSleep 的最终运行值或 smcReady 回调先后时机」。

**结论：fECSupportsDeepSleep=0 这个假设从没有被真正测试过。** 之前「改深睡补丁无效」
的判定是错的——补丁根本没在正确时机生效。

---

## 3. 下一步方案（严格、可确认、单变量）

### 目标
真正把 fECSupportsDeepSleep 置 1（在 SMC ready 回调之前），确认它生效，再看睡眠是否修复。

### 方法 A（首选）：OpenCore Kernel Patch（在 kext 加载前应用）

OpenCore 的 `Kernel > Patch` 在启动早期（内核/KC 装载时）按字节模式打补丁，
**早于 AppleACPIPlatform 的 SMC ready 回调**。这样补丁一定先于回调生效。

补丁内容（把 `cmp eax,3` 改 `cmp eax,1`，13 字节）：
```
Identifier: com.apple.driver.AppleACPIPlatform   (待核对精确 bundle id)
Find:      83F80372 5441C686 DC010000 01
Replace:   83F80172 5441C686 DC010000 01
Count:     1
```
（这 13 字节含 `r14+0x1dc` 引用，在 KC 内基本唯一；若 OpenCore 报「未找到」或
「多处匹配」，再按实际 KC 调整。）

### 确认补丁是否生效（避免又空跑）

补丁生效后，`AppleACPIEventController::systemWillSleep` 的第三参数会从 0→1，
进而改变**唤醒使能配置**。我们已经能在 SLP_EN 时刻抓寄存器（sleepcap），
把当前 `-ngreensleepcap` 的捕获从「显示电源域」扩展为「显示 + PM1_EN + GPE0_EN」：

- 补丁前（shallow）基线：PM1_EN=0x0420、GPE0_EN=0x00A200（已知值）；
- 补丁后（deep）：PM1_EN/GPE0_EN 若**改变** → 证明补丁生效；
- 若不变 → 补丁未命中/未生效，换 OpenCore 的 `Base`/`Identifier` 配置。

### 判定表

| PM1_EN/GPE0_EN 变化 | 睡眠 | 结论 |
|---|---|---|
| 变了 | 修复 | **fECSupportsDeepSleep=0 即根因**，转入固化为永久修复 |
| 变了 | 仍复位 | fECSupportsDeepSleep 非根因（但至少证明了补丁生效，方向排除干净）|
| 没变 | 仍复位 | 补丁没生效，继续调 OpenCore 补丁配置，不算负结果 |

### 风险与回退
- OpenCore Kernel Patch 是可逆的（删掉条目即可）；不写磁盘 kext。
- 若打补丁后启动异常/黑屏：进 OpenCore 选择器用 UEFI Shell 或临时 boot-arg 禁用
  （把该 Patch 条目的 `Enabled` 改 false，或回退 config）。
- 改的是「唤醒使能配置」，理论上可能影响唤醒源（这正是要验证的点），
  睡一次观察即可，不叠加其它变量。

---

## 4. 需要先做/核对的准备项

1. **核对 AppleACPIPlatform 的精确 bundle id**（用于 OpenCore `Identifier`）。
2. **核对 `smcReadyNotifierHandler` 在 KC 内的字节模式唯一性**（离线在归档 KC 上搜
   13 字节，确认 Count=1 能命中且无歧义）。
3. **扩展 `-ngreensleepcap` 捕获 PM1_EN/GPE0_EN**（现有 sleepcap 只抓显示寄存器，
   需要加 PM1_EN 0x1802 / GPE0_EN 0x187C 两个读），构建一份新的 NootedGreen。

这三项我都可以离线做完（不重启、不睡眠），产出一个「带 PM1/GPE 捕获的 sleepcap 构建」
+ 一份「OpenCore Kernel Patch 配置片段」，等你确认后再装。

## 5. 相关文件索引
- EC 协议与字段：`work/linux-ec-对照/三方对比结论-20261104.md`、`EC事件路径审计结论-20261105.md`
- Linux deep S3 零 EC 写：`work/linux-ec-对照/deep-S3跟踪结论-20261105.md`
- fECSupportsDeepSleep 补丁：`work/ec-deepsleep-20261105/test-patch.cpp`、`v2/本轮结论与后续.md`
- 睡眠链反汇编：`work/s3-exit-audit-20261105/低层交接链路审计-20261105.md`
