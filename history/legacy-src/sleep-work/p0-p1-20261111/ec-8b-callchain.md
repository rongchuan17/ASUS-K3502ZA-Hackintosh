# EC 命令 0x8B 端到端调用链(离线复核版)

- 日期:2026-11-11
- 输入:BIOS 312 提取的 `ec-fw-ite.bin`(128 KiB,SHA-256 `50914e930adf9bdb90a382370b8f7f2f5ad1f3c93481d72ffce62a79843568c5`,与 `pfat-PEGA_EC.bin` 同哈希)、同机 DSDT.dsl、OpenCore 配置历史。
- 方法:`disasm51_ite.py` 线性反汇编 + 自写 `xrefs51.py` 字节模式穷举(LCALL/LJMP/MOV DPTR 绝对形式 + 2K 页内 AJMP/ACALL 相对形式),全部命中经上下文人工复核。
- 复跑:`work/bios-re-20261108` 下 `shasum -a 256 ec-fw-ite.bin`、`python3 -B disasm51_ite.py ec-fw-ite.bin <file-offset> <len>`、`python3 -B ../p0-p1-20261111/xrefs51.py ec-fw-ite.bin`。

## 结论摘要

1. **固件里有两条独立的 0x8B 命令入口,都写 `XRAM[0x04F2]`,参数范围都限 `[3,5]`。**
   - 入口 A(ECW2 MMIO 信箱):CMD1(0x0701)=0x8B、CDT1(0x0702)=3/4/5 → `0xEB2E` → `0x04F2 = CDT1`。
   - 入口 B(通道 C 寄存器 0x1510/0x1514):`0x5C26` 收到 selector 0x8B + 参数 3/4/5 → `0xD8E2` → `0x04F2 = 0x0E65`。
2. **DSDT 的 `RBLP = 0x8B` 不是命令**,它是 `SR_T` 发给 `CMD1=0x9A`(块读服务)的**操作参数**。0x9A 处理器 `0xED31` 只做参数搬运和块读,不写 0x04F2。**历史假设中"AML 的 0x8B 与固件表项 0x8B 是同一链"为假**,两条路径字节级确认分家。
3. **AML 没有 CMD1=0x8B 的发送者**(全套 DSDT 中 CMD1 只写 0x80/0x81/0x86/0x87/0x9A/0x83/0x84/0x85/0xB0/0xB1)。BIOS 535 模块静态扫描在已覆盖范围内未见向 EC 写 0x8B(间接寻址盲区保留)。**实际主机侧生产者仍未观测到**。
4. Linux deep 成功轮不使用 0x04F2 请求(恢复前后 `0x04F1/0x04F2/0x04F3 = 00/00/00`),走 VW `0x3202` 轮询直通路径。0x8B 命令链是**备选请求机制**,正常 S3 流程可以不经过它。
5. `0x04F2 = 3/4/5` 之后的下游已复核:`3` → `0xB432 → 0xB47A`(等 SLP_S3# 低,`0xD5D0` 转状态);`4/5` → `0xB4A0`(SLP_S4# 低 → `0x04F6=0xB2` → `0xB2C7` 深关机序列)。与 IT5571-C5 报告一致。

## 入口 A:ECW2 MMIO 信箱(0xFE0D0700 窗口)

DSDT `EC0` 设备定义了三个 MMIO 窗口:ECW1=0xFE0D0380(XRAM 0x0380+)、ECW2=0xFE0D0700(XRAM 0x0700+)、ECW3=0xFE0D0CF0(XRAM 0x0CF0+)。ECW2 字段:offset 0=ESEM(0x0700)、1=CMD1(0x0701)、2=CDT1(0x0702)、3=CDT2、4=CDT3、5=CDT4、6=CDT5。

| 边 | 证据 | 等级 |
|---|---|---|
| 主机写 CMD1(0xFE0D0701 = XRAM 0x0701)= 命令字节,CDT1..5 = 参数,ESEM 置位 | DSDT SR_T 协议(`CDT1=0, CDT2=Arg0, CDT3=Arg1<<1, CDT4=Arg2, CDT5=0, CMD1=0x9A, ESEM=0x0F`,轮询至 CMD1==0);F254 清 CMD1、ESEM=0xF0 | 静态复核(主机写为 MMIO 直通,无固件参与) |
| 信箱服务入口 `0xE98D` 读 0x0701,经 `0x6CFA` 分派内联表 `0xE99F` | `0xE998: MOV DPTR,#0701; E0; 0xE99C: LCALL 6cfa`;表字节 `0xE99F: ea 30 80 | ea 39 81 | ... | eb 2e 8b | ... | ed 31 9a | ... | 00 00 f2 54` | 实测(字节+反汇编) |
| sel 0x8B → `0xEB2E` | 表项 `eb 2e 8b` | 实测 |
| `0xEB2E`:CDT1(0x0702)<3 → 错误 `0xEE37`;≥6 → 错误;∈[3,5] → `0x04F2 = CDT1` | `0xEB2E: LCALL f43d`(F43D: `DPTR=#0702; MOVX A; SUBB A,#03` 借位即 CDT1<3);`0xEB33: MOVX A; SETB C; SUBB A,#05; JNC`(实际减 6,≥6 失败);`0xEB3A: MOV DPTR,#04f2; F0` | 实测 |
| 完成 `0xF254`:CMD1=0、ESEM=0xF0 | `0xF254: DPTR=#0701; A=0; F0; DPTR=#0700; A=#f0; F0` | 实测 |
| `0x04F2` 消费链 | `0xB432`:`0x04F2==3 → 0xB47A`(等 `0x3202.bit0` 低 → `0xD5D0` 转状态 → `0xB391` S3 序列);`0x04F2==4/5 → 0xB4A0`(`0x3202.bit1` 低 → `0x04F6=0xB2` → `0xB2C7`) | 实测(与 IT5571-C5 报告一致) |
| 触发信箱服务的固件侧事件 | `0xE98D` 仅被 `0xD1AD`(0xD1C6)调用;`0xD1AD` 检查 `0x107C.bit1`(0x107C 仅在 0xD1AD 内被访问,疑似信箱事件状态/应答寄存器)。0xD1AD 无绝对形式 xref,由更外层事件链进入 | 部分实测:0xD1AD→0xE98D 边成立;0xD1AD 的上游触发向量未单独定位 |

**该入口的主机可见性**:DSDT `SR_T` 只发 0x9A;全套 AML 没有 CMD1=0x8B。要发 0x8B 只能是 BIOS/UEFI(SMM)、内核驱动或直接 MMIO 工具。Linux `available_events` 侧的观测点应是 `0xFE0D0701`(CMD1)MMIO 写 = 0x8B。

## 入口 B:通道 C 寄存器 0x1510/0x1514

| 边 | 证据 | 等级 |
|---|---|---|
| 通道选择器 `0x0946`:`0x64`→状态 0x1304/数据 0x130A;`0x66`→0x1500/0x1504;**`0x6C`→状态 0x1510/数据 0x1514** | `0xD205/0xFD00` 的 0x0946 分支(`0xD20A: CJNE #64`、`0xD216: CJNE #66`、`0xD26F: CJNE #6c`;0xE034 显式 `0x0946=0x6C` 后调 0xFD00 读 0x1514) | 实测 |
| 0x1510.bit1 事件 → 中断/事件处理 `0x0167` → 置 IRAM[27].bit1 | `0x0167: DPTR=#1510; MOVX; JNB e0.1,172; SETB 27.1` | 实测 |
| 主循环 `0x16DA` 区域:`IRAM[27].bit1` → `0x1730: LCALL 5c26` | `0x172B: JNB 27.1,1735; 0x172E: CLR 27.1; 0x1730: LCALL 5c26` | 实测 |
| `0x5C26` 按 `0x1510.bit3` 分两支;末尾 `0x5C9B: LCALL 6306` → 跳板 → `0xD6CE`,参数 R7/R5/R3 | 反汇编见下;`xrefs51.py` 全镜像穷举:LCALL 6306 仅 0x5C9B 一处,页内 AJMP/ACALL 形式无命中 | 实测 |
| `0xD6CE`:0x0E64=R7(选择器)、0x0E65=R5(参数)、0x0E66=R3(=2);0x0E68 = XRAM[0x0134+R3] = XRAM[0x0136](通道 C 排队计数);`0xD6FD: LCALL 6cfa` | `0xD6CE` 反汇编;`0x0134` 相关逻辑在 0x5C26 路径 B(0x0190+idx 队列、idx=0x0136) | 实测 |
| 分派器 `0x6CFA` 匹配内联表 `0xD700`(键 = 0x0E64) | `0x6CFA` 反汇编(表项格式 [hi,lo,sel];sel 命中后跳 (hi,lo));`0xD700: d7 97 80 ... d8 e2 8b ... da e0 9a ...` | 实测 |
| sel 0x8B → `0xD8E2` | 表项 `d8 e2 8b` | 实测 |
| `0xD8E2`:0x0E68==0 → `0xD9F9`(跳过);0x0E65∈[3,5] → `0x04F2 = 0x0E65` → `0xE967`;否则 → `0xDC77`(错误路径) | `0xD8E2` 反汇编(CLR C/SUBB #03 下界、SETB C/SUBB #05 上界实际减 6) | 实测 |
| `0xE967` 完成尾:读 0x0E6B/0x0E6C 结果对 → `0x5755`(写 0x1511=0xAA 通道应答) | `0xE967` 反汇编 + 0x5755 的 0x1511 写 | 实测 |
| **参数配对约束**:0x5C26 两支都把 R5(→0x0E65)= 当前 0x1514 字节。bit3=1 支选择器=当前字节且先清 0x0136(门 0x0E68=0,必跳过);bit3=0 支选择器=锁存 0x0132。0x0132 全镜像无固件写入者(只读+清),须由主机/硬件在本次事件前写入 | `0x5C26` 全函数反汇编;`xrefs51.py` 0x0130/0x0131/0x0132 扫描 | 实测(0x0132 生产者身份:未证实,见下) |

**该入口的主机可见性**:0x1510/0x1514 不在 DSDT 三个 MMIO 窗口(0x0380+/0x0700+/0x0CF0+)内,也不在标准 mailbox WRITE(0x0300+offset)范围内。主机侧接口(端口/MMIO/OUT-mailbox)身份未证实。0x0132 锁存由谁写入、与 0x1514 是否同一事务配对,是剩余的主要缺口。

## 与 DSDT SR_T / RBLP 的关系(假链排除)

- `SR_T(Arg0, Arg1, Arg2)`:CDT1=0、**CDT2=Arg0**(RBLP 时 = 0x8B)、CDT3=Arg1<<1、CDT4=Arg2、CDT5=0、**CMD1=0x9A**、ESEM=0x0F;轮询至 CMD1==0;按 EDA1==0x80 取 BCNT/BDAT。
- 固件 0x9A 处理器 `0xED31`:读 CDT1..5(0x0702..0x0706)→ 0x0EC1..0x0EC4 暂存 → `F2EE/C40D` 块读服务。**不写 0x04F2/0x04F1/0x04F6。**
- 因此 AML 里唯一的 0x8B(RBLP)落在 0x9A 的块读操作码上,与命令表 0xE99F 的 sel 0x8B(睡眠请求)没有任何字节级连接。两者数值相同、语义不同。
- 附注:通道 C 表 0xD700 也有 0x9A 项(`da e0 9a` → 0xDAE0,通道 C 版块操作),同样与 0x8B 无关。

## AML 可达性审计(2026-11-11 完成)

- 全套 DSDT 的 CMD1 写入已穷举:仅 0x80/0x81/0x87/0x9A/0x86/0x83/0x84/0x85/0xB0/0xB1(RR_M/RR_W/SR_T/SW_T 家族),**无 0x8B 命令发送者**;47 个 `_Qxx`、4 个 WMI 设备不构成反例。
- OC 实际加载 ACPI(2026-11-11 从 /Volumes/OC 只读核对):`ACPI/Add` 12 表,SSDT-EC 仅加 Darwin 假 EC(ACID0001,不覆盖真 EC0);SSDT-PTSMARK/SSDT-IGPU-OFF 在目录但**未加载**;`ACPI/Patch` 3 条 rename(GPI0 _STA/PNLF/_OSI)均不触及 EC0/ECW2/SR_T;`ACPI/Delete` 空。→ 实际生效的 EC0、ECW1/2/3、SR_T/RBLP 命名空间 = DSDT 原件,未受 OC 修改。
- 结论:AML 层不存在把 0x8B 送达固件两条入口的任何路径。

## 主机通道路由修正(2026-11-11 补充)

- 三条主机通道的成对转发目标统一为 **0x626B → 0xD0D3**(非 0x8CC5):调用点 0x0A7F(通道 B 标准 mailbox)、0x1EA0(通道 A)、0x5C46(通道 C 路径 A 的锁存成对转发)。0xD0D3 用 0x78D7 表变换后,以 **selector 0x87** 进入 `0xBBC6` 内层命令执行器(0x0EAF=参数)。
- 0x630B → 0x8CC5(队列生产者)由 0x5D0C(结果通知尾部:0x0E6B→0x0E6F)进入,是另一子系统(结果队列),与 0x8B 链无关。
- 0xBBC6 内层表(0xBBCF):sel 0x80/0x81/0x87/0x88/0x89/0x8A/0x9B/0x90 → 0xBBE8..0xBCD8,是主机命令到内部服务的路由枢纽。通道 C 的 0x8B 不经过此层(0xD8E2 直接写 0x04F2)。

## 覆盖范围与剩余缺口

已覆盖:
- 128 KiB 全镜像对 0xD6CE/0x6306/0x5C26/0x1730/0x626B/0x6301 的绝对转移(LCALL/LJMP/MOV DPTR)与 2K 页内 AJMP/ACALL 相对转移穷举;
- 所有 17 处 `LCALL 6cfa` 的内联表逐一检查,仅 0xD700 与 0xE99F 两张表含 0x8B 项;
- 0x04F2 的全部 8 处写入点归属(0xD8FB=入口 B、0xEB3A=入口 A、0xB432/0xB43C/0xB49B/0xB4C7/0xD5D0/0xD5D9=消费/清除);
- AML 全套 CMD1 写入清单与 RBLP 唯一出处。

剩余缺口(按框架 P1 停止条件记录):
1. **主机侧 0x8B 实际生产者未观测到**。AML 无发送者;BIOS 扫描覆盖内未命中(间接寻址盲区);Linux/macOS 实测均无 0x8B 发送证据。结论:0x8B 命令链是完整可执行的备选睡眠请求机制,但现有证据中没有任何正常睡眠流程调用它。
2. 入口 B 的 0x0132 锁存写入者与 0x1510.bit3 语义未证实(固件无写入者,须主机硬件接口资料或现场捕获)。
3. 入口 A 的 0xD1AD 上游触发向量未单独定位(0x107C 事件寄存器仅见一处使用)。
4. 未逐字节验证 ITE 官方寄存器名(0x1510/0x1514 的硬件接口名称沿用"通道 C"工作命名)。

## 后续观察点(供 Linux 被动采集资格核对,本轮不执行)

- 观测 CMD1(MMIO 0xFE0D0701)写 0x8B:需覆盖 SystemMemory ECW2 写(非普通 acpi_ec I/O 路径,可能经 MMIO 直写,无 EC 传输事件)。
- 观测通道 C 0x1514/0x0132:主机接口身份未定,普通 acpi_ec 跟踪无法保证覆盖。
- 已知阳性标定缺失:现有 Linux deep 成功轮不经过 0x8B(VW 直通),不能作为 0x8B 的阳性标定。按框架,此包离线阶段以"定位并验收两条调用链 + 假链排除"为完成标准,Linux 采集资格未满足 → 移交 P2/P3 判定。

## 软件验证路线(无示波器替代,2026-11-11 设计,2026-11-11 S1 已验证)

入口 A 可用主机软件在 S0 下端到端验证(不睡眠、不重启):按 SR_T 协议向 ECW2 信箱发 CMD1=0x8B,预期 0xEB2E 把 CDT1∈[3,5] 写入 0x04F2,错误路径(CDT1 越界)经 0xEE37→0xEF20 写 EDA1=0xFF 后照常清 CMD1(F254)。**2026-11-11 实测通过**:N1 阴性 EDA1=0xFF;N2 阳性采样命中 0x04F2=0x03,约 2 秒后自我归 0 —— 2 秒为 0xB47A→0xAE10→0xCBB2→0xD073 的 Timer1 超时握手(TH1/TL1=0xBFFF),期间 EC 主循环(含信箱服务)被占用,RR_M 超时属预期。方案与工具见 [8b-software-verify.md](8b-software-verify.md) 与 `ecw2-8b.c`/`8b-verify.sh`。此验证证明"链可执行";"正常睡眠流程是否调用它"仍是 Linux 被动观察的问题。

## 可复跑命令

```sh
cd '/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/bios-re-20261108'
shasum -a 256 ec-fw-ite.bin pfat-PEGA_EC.bin        # 期望 50914e93… 双双一致
xxd -s 0xd71e -l 6 ec-fw-ite.bin                     # d8e2 8b d9 06 8c
python3 -B disasm51_ite.py ec-fw-ite.bin 5c26 79 6306 05 d6ce 32 6cfa 26 d8e2 24
python3 -B disasm51_ite.py ec-fw-ite.bin b432 dd ae10 1b d459 07 d5d0 20
python3 -B disasm51_ite.py ec-fw-ite.bin e98d 12 e99c 06 eb2e 18 f43d 08 f254 0c
python3 -B disasm51_ite.py ec-fw-ite.bin ed31 20 dae0 20 e967 1a
python3 -B ../p0-p1-20261111/xrefs51.py ec-fw-ite.bin
xxd -s 0xd700 -l 96 ec-fw-ite.bin                     # 通道 C 表
xxd -s 0xe99f -l 0x91 ec-fw-ite.bin                   # ECW2 信箱表
```
