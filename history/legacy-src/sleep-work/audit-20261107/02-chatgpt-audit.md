# ChatGPT 服务器睡眠审计树 · 只读审计

- 审计时间：2026-11-07
- 审计对象：
  - `work/asus-sleep-audit-20261030/`
  - `work/asus-sleep-handoff-20261103/`
  - `work/asus-sleep-handoff-20261027/`
  - `work/asus-sleep-case/`
- 下文路径默认相对于 `/Users/a123456/Documents/ChatGPT/服务器/work/`。
- 审计方式：目录/规模清点 → 完整阅读核心状态文件 → 对 2,366 份 md/txt/json 做定向全文检索（grep -I / `--include`）→ 抽取每一轮睡眠/电源实验。**未改 EFI、未执行电源动作、未使用 sudo、未读取密钥/凭证。**
- 结论先行：**这棵树记录的是 2026-10-24 → 2026-11-04 的工作，比 2026-11-07 现状总结早 3 天；树内没有任何一次"有效无加速对照"，也没有一次完整睡眠/恢复成功。** 树内还留有 2026-10-24～10-29 的更早失败史（含另一种故障签名），这部分在最新总结中完全缺失。

---

## 1. 目录与文件规模

| 目录 | 体积 | 文件总数 | md/txt/json | 顶层条目 | 最新 mtime |
|---|---:|---:|---:|---:|---|
| `asus-sleep-audit-20261030` | 3.8 GB | 32,492 | 2,278 | 77 个目录 + 9 个文件 | 2026-11-04 11:05 |
| `asus-sleep-case` | 109 MB | 604 | 66 | 38 | 2026-10-28 13:01 |
| `asus-sleep-handoff-20261027` | 17 MB | 28 | 18 | 7 | 2026-10-28 17:20 |
| `asus-sleep-handoff-20261103` | 308 KB | 24 | 4 | 5 | 2026-11-03 01:15 |
| **合计** | **≈3.9 GB** | **33,148** | **2,366** | — | — |

补充：

- 3.8 GB 中绝大部分是 EFI/kext/二进制备份、iotrace 与大 pmset 日志；`rtc-protocol-reader-v1` 453 MB、`worker-pm-audit-20261031` 410 MB、`preboot-capture-v1` 371 MB、`fw-idle-nodrop-v1` 361 MB。
- 树内共 **31 个 `case.json`**（含 export 副本；去重后约 17 个独立 case）。
- 文档量最大的子目录：`preboot-capture-v1` 288、`fw-idle-nodrop-v1` 169、`native-rtc-log-v1` 115、`rtc-trace-control-v1` 107、`worker-pm-repair-20261103` 105、`rtc-alarm-control-v1` 104、`stage-journal-v3` 103。
- 关键检索词命中：`Entering Sleep` 62 文件、`0x1F` 64、`Failure during sleep` 27、`Sleep Wake Failure` 54、`IONDRVFramebuffer` 50、`hibernatemode` 48、`noig` 26、`NoDrop` 29。
- **`_PRW`、`acpi-wake-gpe`、`RTCMemoryFixup` 全树 0 命中**；`rtc-blacklist` 仅 1 处提及（且是"查询 data not found"）。即 2026-11-05/06 的 EC-GPE / `_PRW` / SSDT-EC-PRW 工作在**本树中不存在**。

---

## 2. 睡眠/电源实验时间线

> 说明
> - 2026-10-27～10-28 的原始文档用洛杉矶本地时（-0700），10-30 之后用北京时间（+0800）。表中保留文档原始日期。
> - "授权/回退"列只描述该轮 case 自己记录的授权与回退是否闭环；所有电源动作均为**用户手动**执行，助手 `power_actions` 始终为空。
> - `pmset` 的 `Failure during sleep` 行是**下一次启动导入故障码的时间**，不是睡眠/复位瞬间。这一点对读表非常关键（见 §6）。

| # | 日期（本地） | 配置改动 / 实验 | 结果 | 判定 | 授权 / 回退 |
|---|---|---|---|---|---|
| 0 | 2026-10-24～10-26 | 树内无 case 文件的早期阶段（推测为图形栈尚未完全接管期） | 失败签名不是 0x1F，而是 **`Some drivers failed to handle setPowerState`**，列出 `IGPU()`（括号内为空、未列 provider）、`PEG2(IONVMeController)`、`TXHC/XHCI`、`CNVW(AirportItlwm)`、`I2C0/I2C4(VoodooI2C)`、`HDEF()` | 失败（另一种故障形态） | 无授权/回退记录 |
| 1 | 2026-10-25 21:37（-0700） | 原始 `hwSaveNVRAM` 保留虚函数槽 panic（`Kernel-2026-10-25-213752.panic`） | prepareToExitWake→hwSaveNVRAM+0x16a 真调用栈 | 已定位 panic；后续做单调用点返回 Unsupported 绕过 | 绕过 applied；非睡眠修复 |
| 2 | 2026-10-26 起 | 0x1F 开始取代 setPowerState 签名（10-25 22:02 PDT 起连续 8 次 1F） | 自动重启，`shutdown cause 5`，`Failure during sleep: 0x1F` | 失败 | 无 |
| 3 | 2026-10-27 02:42（-0700） | **S1** 加速模式 + `nvramfix=applied` | 睡死/重启；shutdown cause 5；**无新增故障报告、无 panic** | 失败；排除"本轮未加载 S1/未应用绕过"这一取证不确定性 | 单次测试；未单独回退（后续换 S2） |
| 4 | 2026-10-27 02:56（-0700） | **整个 GPU 栈关闭**（去 IGPU device-id/ig-platform-id，禁用 NootedGreen） | 请求后 `System sleep prevented by kPMChildPreventSystemSleep`，阻止者 `.Display_boot` = `IONDRVFramebuffer`；实际睡眠 **0 次** | **无效对照**（不是"无 GPU 仍睡死"） | 停在 control 配置；后恢复 normal |
| 5 | 2026-10-27 10:19（-0700） | **S2 原生 framebuffer**（`-ngreenfbdpms`） | `prepareToExitWake` 373 ms 正常返回、lifecycle=4；随后仍自动重启，导入 1F | 失败；证明该原生调用返回 ≠ 睡眠可用 | 恢复 config（撤 `-ngreenfbdpms`），保留 S2 |
| 6 | 2026-10-27 20:04（-0700） | **S2 定制显示分支 + AC `hibernatemode 3→0`** | 唤醒尝试后 **GUI 冻结**、Caps Lock 有反应、119 条用户态心跳持续；20:05:52 / 20:06:32 两份 WindowServer WATCHDOG（40/80 s），栈为 `IGScheduler5::checkForProgress` / `IGAccelEventMachine::eventTimeout`；用户强制关机 | **症状改变，不是自动重启**；未证明完成 S3，不能归因单一设置 | 已恢复 AC hib=3 |
| 7 | 2026-10-27 20:25（-0700） | **S2 原生显示 + AC hib=0** | 原生调用正常返回；进入睡眠后日志空白；20:46:30 新启动；导入 1F | 失败（2×2 矩阵最后一格） | 已恢复 AC hib=3 |
| 8 | 2026-10-28 01:02（-0700） | **S4 PM 门控候选** `9034FDAD-7F3C-3CA5-86F4-BACDDAC6EAB8`（worker 准入/排空） | 手动睡眠后在等待中自动重启，未尝试唤醒；门控计数 `sleep_calls/drained/wake_returns/reopened` 全 0；新启动后仅新增 `gpuRestart` | 失败；**门控是否真正参与未被证明**；第二次测试取消 | 已恢复 S2 `19180114…`；S4 撤回 |
| 9 | 2026-10-31 01:56（+0800） | 原 v9 + preboot-capture（UEFI 读取） | 自动重启；UEFI 观察点 `SleepWakeFailureString/Panic/sleepwake_diags` 全 0xE；仅 96 B 旧 PanicInfoLog；boot-args 正对照正常 | 失败；后确认中间误入 Windows，**"故障后无留存"推论被撤回** | 单次授权，已用 |
| 10 | 2026-10-31 02:16 / 02:20 | 连续两次睡眠（A/B） | A：02:16:45 Entering Sleep → 02:18 重启进 macOS；B：02:20:43 Entering Sleep → 重启**直入 UEFI**，未启动任何系统；B 无归属明确的 1F 报告 | 失败；B 的采集顺序有效但无目标变量 | 无新授权 |
| 11 | 2026-10-31 13:23 | 常规睡眠 | 13:24 重启并导入 1F；13:25:10 生成 Sleep Wake Failure（1F） | 失败 | 无 |
| 12 | 2026-10-31 13:26 | 常规睡眠 + UEFI 先读 RTC | 13:26:25 Entering Sleep → 重启直入 UEFI；**RTC 协议读出 `000000000000001f`（任何 OS 启动之前）** | 失败；首次把 1F 限定在 RTC/低层区间，而非"macOS 启动后写坏" | 单次授权，已用 |
| 13 | 2026-10-31 20:06 | `rtc=2` 原生 RTC 日志 | 20:06:16 Entering Sleep → 重启直入 UEFI；**UEFI RTC 原始 1F / 原生 AppleRTC B7=1F / 根域 PMStatusCode=31 三点一致**；无有效栈 | 失败；1F 传递链闭合，但仍不能区分 RTC 尾段/ACPI 入口/早期恢复 | 单次授权，已用 |
| 14 | 2026-10-31 21:21 | **FW idle NoDrop** `E2EDFE4B-…`（关自定义强制 FW idle 回收，`-ngreenrc6fwnodrop`） | 21:21:30 Entering Sleep → 自动重启；实际 `drop=0 / route=1`；1F；无栈 | 失败；**该开关单独不足以修复**（干净单变量） | 恢复 B366 原包 |
| 15 | 2026-11-01 14:32 | kernel journal 资格（内核写 4 KiB wired 页 + 普通重启读回） | 普通重启留存 **通过**；故障复位留存未验证 | 工具资格部分通过 | 2 次普通重启授权，已用 |
| 16 | 2026-11-01 17:49 | **stage-journal-v3**（8 个原生 hook、默认不 arm） | 18:39:58 Entering Sleep → 自动重启；读回页 80 B 身份头第 0 字节即失配，有效阶段事件 **0**；仍有 1F | 失败；**记录通道无法跨该故障留存** | 单次睡眠授权，已用；恢复基线 |
| 17 | 2026-11-01 19:27 | **合盖睡眠（原配置、无任何探针）** | 19:28:07 Entering Sleep（电池 100%）→ 19:28:42 新启动 → 19:29:04 导入 1F；无 panic 报告 | 失败；**证明 1F 在没有诊断模块时同样出现**（自然对照） | 非计划实验；用户澄清为合盖后自行重启 |
| 18 | 2026-11-01 21:37 | **RTC alarm control** `e9af3bc7-…`：保留原生 1F 记录，仅跳过其后的末段 wake 闹钟编程 | 21:38:09 Entering Sleep → 21:38:50 新启动 → 1F | 失败；**该分支不是必要条件**（单变量） | 单次授权，已用；恢复原环境 |
| 19 | 2026-11-01 22:37 | **RTC trace control** `f3dc151e-…`：恢复闹钟设置，仅 NOP 掉一处原生晚期 1F 诊断调用 | 22:37:24 Entering Sleep → 重启；PMStatusCode=0（故意移除 1F 写入）；**随后启动 panic：fbTimingsWorker → hwCRTCToIODetailedTimingInformation+0x499，`divq %rcx`，RCX=0，RVA 0x6c0c7，uptime 47.9 s** | 失败；该分支不是必要条件；**新引入的启动除零 panic 被单独定位** | 单次授权，已用；恢复；产出 divguard |
| 20 | 2026-11-02 15:14 | **guarded current state**（B366 + 时序除零防护） | 15:14:51 Entering Sleep → 15:22:15 新启动 → 1F；无新 panic；305 个 EFI 文件逐哈希一致 | 失败；除零防护有效但**不修睡眠** | 单次授权，已用；305 文件核对 |
| 21 | 2026-11-02 22:08 | **Sleep0 原生准备候选** `C1735B15-…`（`-ngreenasusfullsleep`，仅 FB0 Sleep=0 交回原生） | 23:08:27 Entering Sleep → 23:09 自动重启（1F）；**第一、二次恢复启动停在 `-v`，用户两次强制关机**；第三次恢复。失败启动 DDI0 AUX 超时 679/348、EDID offset 失败 1/1（成功启动 14/0） | 失败；候选是否执行未被证明（无事件 56/57） | 单次授权，已用；候选保持未装 |
| 22 | 2026-11-03 00:44 | **原生 `-noig` 对照** `45323a7a-…`（只加 boot-arg，不换 kext） | 普通启动后**只见鼠标、无桌面**（键盘可登录）；`3D Debug Info: 1 101` 证明确实命中 `-noig` probe 退出；资格失败，**实际睡眠 0 次** | **无效对照**（新控制资格失败）；不能排除加速器/GPU | 已恢复原 config；01:03 手动恢复启动 |
| 23 | 2026-11-03 18:17 | **ggtt-direct-repair** `0861AD04-…`（direct GGTT 修复 + LRCA） | 仅普通启动/日常功能资格通过；`repairs=0`、`errors=0`、`activeLeases=0`；**未做睡眠测试** | 未验证（条件修复未触发） | 已恢复 305 基线 |
| 24 | 2026-11-03 19:13 | **FW idle awake quiesce** `C854843C-…`（60 s 清醒截止 + watchdog 排空） | 睡眠前见证：watchdog phase3/Paused、493 dispatch=493 completed、rearms 493、两次采样冻结；20:45:06 Entering Sleep → 自动重启；1F | 失败；**该 optional FW idle watchdog 在睡眠中持续运行不是复位必要条件**（干净单变量） | 单次授权，已用；恢复 B366 |
| 25 | 2026-11-03 20:59 | **fwquiet + stop-contract** `6D1A0A03-…`（关电分类器 + stop 契约） | 21:09:03 睡眠请求 → 21:09 自动重启，恢复启动被用户打断；11-04 00:59:45 导入 1F；`stop_status`: entries=5、poweroff/serviceStop/nativeCalls 全 0 | 失败；**shutdown 分支从未被观测执行，不能据此排除该修正** | 单次授权，已用；恢复原基线 |
| 26 | 2026-11-04 09:44 | 双机调试（Linux 路由器 192.168.5.2 + 有线 SSH + KDP 客户端） | 有线 SSH 通（100baseTX），远端无 LLDB；KDP 传输与客户端均未资格 | 未验证；**无睡眠动作** | 无 EFI 写入/电源动作 |

### 2.1 树内日志可证、但没有对应 case 的失败导入

> 本小节日期按 **+0800** 归组（与树内 10-31 之后的文档一致）；UTC 去重后共 33 个唯一事件。

对全部 `pmset-log.txt` 去重后，`Failure during sleep` 共有 **33 个唯一事件**（原始 48 行，其中 15 行是同一事件在 -0700/+0800 两种时区渲染下的重复）。文档化的实验约 20 轮，其余导入事件集中在：

| 日期段 | 数量 | 签名 | 树内是否有 case |
|---|---:|---|---|
| 2026-10-24～10-26 | 13 | 10-24/25/26 12:37 为 setPowerState；10-26 13:02 起为 0x1F | **无**（只有 10-25 原始 panic 报告） |
| 2026-10-28 | 5 | 01:10、01:21、11:46、16:27 为 1F；**12:41 为 `0x3405F9000000012 : Informing clients about upcoming changes panic`** | 仅 01:02 S4 case；另 4 次无 case |
| 2026-10-29 | 2 | 1F（02:11、13:56） | **无**（Issue 文档只顺带提到"10-29 13:55 前后远端测试"） |

结论：**树的"实验记录"覆盖率明显低于日志本身。** 至少 13 次睡眠失败发生在第一份 case 之前，且包含与 0x1F 完全不同的 `setPowerState` 签名和一次 `0x3405F9…` panic 签名。

---

## 3. 分类汇总

### 3.1 已排除项（树内证据支持）

| 方向 | 证据 | 边界 |
|---|---|---|
| "本轮没加载补丁/没应用 NVRAM 绕过" | S1 测试：实时 UUID + `nvramfix=applied` 直接核验后仍失败 | 只排除取证不确定性 |
| 保留槽 `hwSaveNVRAM` panic 本身 | 单调用点返回 Unsupported，applied | 不是完整睡眠修复 |
| hibernate 镜像/`hibernatemode` 作为**唯一**原因 | 10-27 2×2（定制/原生 × hib3/hib0）全失败 | 矩阵不干净（唤醒时机不同），见 §4 |
| FW idle 强制回收（NoDrop） | 10-31 `drop=0/route=1` 仍 1F | 只排除"强制回收"这一支 |
| optional FW idle watchdog 持续运行 | 11-03 睡前 watchdog 完整冻结仍 1F | 不排除核心 ForceWake/其他 worker |
| RTC 末段 wake 闹钟编程 | 11-01 第一轮单变量仍 1F | 不排除 RTC 全部 |
| 单处晚期 1F 诊断调用 | 11-01 第二轮单变量仍复位 | 不排除 RTC/ACPI |
| `-noig`（原生 probe 退出）作为对照 | 只加 boot-arg 即命中原因 101，但桌面不可用 | **对照无效，不是排除 GPU** |
| 整个 GPU 栈关闭作为对照 | `IONDRVFramebuffer/.Display_boot` 阻止睡眠 | **对照无效** |
| 无加速时"是 GPU 导致" | 两次对照均无效 | GPU 仍**既未排除也未坐实** |
| DisableRtcChecksum 与 `rtcWrite(0xffff)` | OpenCore 补丁把 4 处校验写改成越界 0xFFFF，原生在端口 I/O 前拒绝 | 这些错误是**预期产物**，不是新 RTC 故障 |
| 睡眠类型 `type7` = S0 | 精确映射：默认 flags 下 type7→ACPI 3；两次启动 ACPI 能力均只有 S3/S4/S5 | 最终平台参数仍未观测 |
| SMC `shutdown cause 5` 作为软件正常关机证明 | 所有 3564 条均为 cause 5 | 不能证明走过完整关机流程 |
| 普通 RAM/NVS 通道跨失败留存 | 普通重启通过；故障复位页身份失配、0 有效阶段 | 通道本身被排除用于该故障 |

### 3.2 失败项（明确试过、明确没修好）

S1、S2 原生显示、S2+hib0（两格）、S4 PM 门控、RTC alarm control、RTC trace control、Sleep0 C173、FW idle NoDrop、FW idle awake quiesce、fwquiet+stop-contract、guarded current state、stage-journal-v3 捕获轮。

其中**有判别力的单变量失败**（真正能排除某条支路）只有 4 条：

1. NoDrop：关掉强制 FW idle 回收仍失败。
2. RTC 末段闹钟编程：跳过仍失败。
3. 单处晚期 1F 诊断调用：跳过仍失败。
4. FW idle watchdog 排空：睡前已冻结仍失败。

其余多为"候选参与未证明"（S4 门控计数 0、Sleep0 无 56/57、stop-contract `nativeCalls=0`），**失败只能说明"该组合没修好"，不能说明"该机制无关"**。

### 3.3 有效对照（树内真正的对照）

| 对照 | 结论 | 路径 |
|---|---|---|
| **Linux 同机 s2idle + deep S3**（boot_id `cdd9e220…` 两轮不变；s2idle entry/exit 153.6/299.9；deep 有 `Preparing to enter system sleep state S3`、NVS save/restore、`Waking up from system sleep state S3`） | 硬件/固件具备 S3 能力；问题在 macOS 侧 | `asus-sleep-case/Linux-results-analysis.md` |
| **Linux 与 macOS FACP 字节相同**（FACP flags `0x23c4f5`，`LOW_POWER_S0_IDLE_CAPABLE=1`，PM1a=0x1804） | "有 S0 idle 位所以没有 S3"不成立 | 同上；`asus-sleep-case/acpi-findings.json` |
| **合盖睡眠、原配置、无探针**（11-01 19:27） | 1F 不依赖诊断模块 | `post-reset-route-audit-20261101/排查结论与下一候选边界.md` |
| **早按键返回**（11-01 21:37:37 请求 → 5.25 s 活动 → `kPMCPUAssertion`，**无 Entering Sleep**） | 早期"返回"发生在尚未进入睡眠前，不是 S3 唤醒 | `early-key-wake-observation-20261102/结论.md` |
| **RTC 三点一致**（UEFI 原始 / AppleRTC B7 / PMStatusCode=31） | 1F 位于 RTC/低层区间且可跨复位保存 | `native-rtc-log-v1/cases/pair-20261031-200257/after-20261031-202118/本轮结论.md` |

### 3.4 未验证项（开放）

1. **GPU 是否必要**：没有任何一次"有桌面 + 无加速器 + 真实进入睡眠"的合格对照。
2. **ACPI 最终参数 / SLP_EN 前后 / 早期 CPU 恢复边界**：只有静态反汇编，无现场。
3. **RTC `setAlarmEnable` 是否返回、故障时闹钟有效位/目标日期**：未观测。
4. **EC phase2 在故障回调中的实际状态**：只验证了静态分派链"EC phase2 在 RTC 1F 之前"。
5. **跨失败复位的持久记录**：RAM、UEFI NVRAM、kernel journal、RTC 阶段区全部未通过。
6. **S4 门控是否真正参与**：`sleep_calls=0`。
7. **Sleep0 候选是否执行**：无事件 56/57。
8. **stop-contract 是否执行**：`nativeCalls=0`、shutdown 分支未观测。
9. **FW idle awake quiesce**（C854）除 watchdog 外的 direct LRCA 分支：未触发。
10. **GGTT direct repair**：`repairs=0`，从未在故障路径执行。
11. **AUX/VDD 契约修复**：`enableVDDForAux` 被路由到 void 的 `releaseDoorbell()`、调用者读 EAX；只做了离线 21 项/8 组寄存器复核，未部署。
12. **worker PM 准入/排空（worker-pm-repair）**：只到 ASan/TSan/单编译单元，无真实 PM 绑定、未安装。
13. **KDP / 双机调试**：有线 SSH 通；Wi-Fi KDP 被证明没有原生调试收发实现（`AirportItlwm` 8 个调试槽全继承 `IONetworkController` 默认桩）；KDP 传输/客户端均未资格。
14. **本树之外的 11-05/11-06 项目**（EC deepsleep、powernap/womp、SSDT-EC-PRW、-noig 重做、v3 EC skip）**在本树中完全没有记录**，本审计无法核验。

---

## 4. 与 `reference/睡眠问题现状总结-20261107.md` 对照

### 4.1 一致的结论

- 机器、系统、OpenCore + 本地 NootedGreen、Iris Xe 46A6 / spoof 9A49。
- Linux 同机 s2idle 与 deep S3 正常，问题在 macOS 侧。
- `hwSaveNVRAM` 保留槽 panic 已单独绕过，解决 panic 但**不是**睡眠修复。
- 旧"整个 GPU 栈关闭"被 `IONDRVFramebuffer/.Display_boot` 阻止，属无效对照。
- 2026-11-03 原生 `-noig` 只有鼠标无桌面、实际睡眠 0 次、已恢复。
- RTC 两轮旁路（末段闹钟、晚期 1F 诊断调用）均失败。
- RAM 阶段日志跨该故障留存为 0 有效阶段。
- `ngreenSched=4` 在 `-disablegfxfirmware` 下实际选到 scheduler 5。
- 上游 Issue #4 作者自己的 XPS 系统睡眠未解决。

### 4.1b 五个重点项（用户点名）逐条对账

| 主题 | 树内事实 | 与最新总结的关系 |
|---|---|---|
| **hibernatemode 0** | 10-27 完成 2×2：定制/原生显示 × hib3/hib0。定制+hib0 = **GUI 冻结**（Caps Lock 有反应、119 心跳、WindowServer `IGScheduler5::checkForProgress` 40/80 s watchdog）；原生+hib0 = 自动重启 1F。均已恢复 AC hib=3 | 总结只写"22:19/23:58 仍复位 → 不是原因"，**漏掉 10-27 的症状改变**；11-06 是对同一方向的新一轮，但重复的是"复位"格，不是"冻结"格，不能据此说矩阵已全覆盖 |
| **EC 写** | 树内**没有** EC vendor 寄存器读写实验。只有静态链"EC phase2 先于 RTC 1F"，且 `actual_failure_callback_state_observed=False` | 总结的"macOS 根本不写 / Linux 也不写"来自树外 11-06；在本树中只能记为**未验证**，不能记为"已排除" |
| **RTC 旁路** | 11-01 两轮独立单变量（末段 wake 闹钟编程、晚期 1F 诊断调用）均失败；另外 UEFI 在任何 OS 前已读出原始 1F，且 UEFI/AppleRTC/PMStatusCode 三点一致 | 与总结一致，但总结漏了 pre-OS 1F 和三点一致这两条最强证据；"RTC 校验和不是原因"应补充"`rtcWrite(ffff)` 是 DisableRtcChecksum 的预期产物" |
| **noig 对照** | 11-03 只改 boot-arg，`3D Debug Info: 1 101` 证明确实命中原生 probe 退出；但**只有鼠标、无桌面**，资格失败，实际睡眠 0 次，已恢复 | 总结判为无效控制，正确。风险在于"再试一次 noig"会复现同一资格失败；新对照必须同时满足"可用桌面 + 原生 FB + 无 IONDRV 阻睡" |
| **powernap / proximitywake / womp** | 树内基线（截至 11-03）：Battery `powernap=0/proximitywake=0`；**AC `powernap=1/proximitywake=1/womp=1`**；无任何"全部置 0"实验 | 11-06 是**首次**测试，不是"重复确认"。总结把它放进"不再重复"清单会让读者误以为已有历史对照 |

### 4.2 矛盾 / 需要修正

1. **"睡眠进入 S3 后约 4 秒冷复位"**
   树内所有原始分析都明确：**1F 写在 `setAlarmEnable`/`rtcRecordTracePoint` 内部，之后仍可能有 trace 尾段、闹钟设置、`AcpiEnterSleepState`、SLP_EN、真实 S3、自动唤醒、早期 CPU 恢复**；因此 1F 不能证明"已进入 S3"。11-06 的秒表（电源灯灭 21.18 s → 亮 25.10 s）是**新观测量**，但把它直接写成"S3 驻留 3.92 s"仍是解释，不是实测 S3。建议表述为"**电源灯熄灭→亮起 3.92 s**"，并注明 ACPI 入口仍未取到。
   证据：`rtc-alarm-boundary-audit-20261031/分析.md`、`late-entry-audit-20261031/审计结论.md`。

2. **"HID 在线时 1–2 秒被唤醒 → 还没到 ~4 秒故障点 → 存活"**
   树内唯一可区分的早期返回是 11-01 21:37:37：请求后 **5.25 s** 发生的是 `kPMCPUAssertion` 阻止 + full wake，**该窗口没有 `Entering Sleep`**。也就是说机器**根本没进入 S3**，不是"S3 里 1–2 秒被叫醒"。总结把"睡前被 HID 打断"写成了"S3 内早醒"，机制上矛盾。
   证据：`early-key-wake-observation-20261102/结论.md`。

3. **"无 panic"**
   只对最近几轮 1F 成立。树内更早历史有：
   - 10-24～10-26 的 `Some drivers failed to handle setPowerState`（IGPU/PEG2/TXHC/XHCI/CNVW/VoodooI2C/HDEF）；
   - 10-28 12:41 的 `0x3405F9000000012 : Informing clients about upcoming changes panic`；
   - 11-01 22:40 的 `divq %rcx` 除零 panic（后续启动，非睡眠现场）。
   "无 panic"应限定为"**最近的 1F 复位轮次没有留下睡眠现场 panic**"。
   证据：`evidence-20261101-185018/pmset-log.txt`、`rtc-trace-control-v1/.../本轮结论.md`。

4. **"PCH 看门狗 CWDT EN=0, STS=0"**
   本树只有 `CWDT` 作为 ACPI 设备的证据：`_STA=15`、`IODeviceMemory address=6228`（= **0x1854**），**没有任何 EN/STS 寄存器读取**。0x1854 地址与总结一致，但"EN=0/STS=0"在本树中无出处，若来自 11-06 PMIO 应标明来源。
   证据：`preboot-capture-v1/cases/sleep-20261031-015436/ioreg-root.txt`。

5. **"RTC 闹钟 CMOS AIE=0, SET=0 → 没有闹钟在跑"**
   树内相反地强调：本机 **DayAlarm=0x0D 且被启用**（三份原生 AppleRTC 启动日志均记录 "DayAlarm register at 0xd"）；`rtc_actual_sleep_alarm_state_observed = False`、`rtc_alarm_hypothesis_proven = False`。总结的结论可能对，但**证据强于本树**，应注明是 11-06 新测量。
   证据：`rtc-alarm-boundary-audit-20261031/分析.md`。

6. **"hibernation / standby 不是原因"**
   树内 10-27 的 hib0 两格并非都"复位"：定制显示 + hib0 的那一格是 **GUI 冻结 + Caps Lock 有反应 + 119 条心跳 + WindowServer watchdog**，用户强制关机；只有原生 + hib0 是自动重启。树内明确写"结果由自动重启变为唤醒后 GUI 冻结，与 hib0 有关，但未证明 S3 完成，不能宣称休眠镜像是根因"。总结把整个方向压成"不是原因"，丢失了"同一改动改变了故障形态"这一最有信息量的观察。
   证据：`asus-sleep-case/hib0-fake-evidence/analysis.md`。

7. **EC 写方向**
   本树完全没有 EC vendor 寄存器读写实验；只有 `pre-sleep-tail-audit-20261102` 的静态结论"EC phase2 在原生回调路径上先于 RTC 1F"，且 `actual_failure_callback_state_observed=False`。总结里"macOS 根本不写 / Linux 也不写 / EC 写不是根因"来自 11-06，树内无法核验，也不能用树的证据反驳——但**不能写成树内已排除**。

8. **`powernap/proximitywake/womp`**
   树内基线（截至 11-03）是：Battery `powernap=0/proximitywake=0`，**AC `powernap=1/proximitywake=1/womp=1`**；没有任何一轮"全部置 0"的实验记录。总结把它们列入"已排除"，但这一步在树内没有历史对照，属于 11-06 的**首次**测试，不是"重复确认"。
   证据：`asus-sleep-case/native-hib0-result/hibernate-control-restored.json`、`evidence-20261101-185018/pmset-custom.txt`。

9. **"当前机器状态"不可与本树混用**
   总结的 NootedGreen `8F881622…`（v3 EC-skip）、`rtc=2`、`-ngreenasusecskip`、pmset 全 0、boot UUID `A724CC88…` 都是 11-06/11-07 状态；本树最后一笔核验是 11-04、B366 `337031076…`、305 文件、AC pmset 3/1/1/1/1。两者不是同一时点，**不能把树的"已排除"直接迁到新配置上**。

10. **"EC0 acpi-wake-gpe=110 / SSDT-EC-PRW"**
    本树的 ACPI 清点是 45 张表、25 张 SSDT（14 原生 + 11 注入），注入表里是 `SSDT-EC.aml`，**没有 SSDT-EC-PRW、没有 `_PRW`、没有 `acpi-wake-gpe`**。这是一个 11-05/06 新增配置，总结应明确标注"新增"，并说明它未在本树的历史 ACPI 基线上验证过。

### 4.3 遗漏（树内有、总结没有）

1. **完整漏掉 Sleep0 候选（2026-11-02）**：`C1735B15` 一次睡眠失败 + **两次 `-v` 启动失败/两次强制关机** + DDI0 AUX 679/348 vs 14 + EDID offset 失败。总结的"已排除/开放问题"完全没有这一轮，而它是唯一一次"把 Sleep=0 交回原生"的候选。
2. **完整漏掉 S4 PM 门控（2026-10-28）**：这是**唯一一次真正按总结 §8.A 的方向（worker PM 准入/排空）做的实机候选**，结果失败且门控计数为 0。总结把"GPU PM 准入/排空"列为"唯一有静态证据的方向"，却没有提这次已经试过、且未能证明参与。这是最重要的遗漏。
3. **漏掉三次 FW idle 实验**：NoDrop（10-31）、awake quiesce（11-03）、fwquiet+stop-contract（11-03）。总结全文没有 "NoDrop"/"FW watchdog"/"stop contract" 任何字样。
4. **漏掉 10-24～10-29 的早期失败史**（13+ 次，setPowerState 签名、`0x3405F9…` panic），导致"无 panic"和"1F 是唯一签名"的印象失真。
5. **漏掉 10-31 的 pre-OS RTC 原始 1F**（13:26、20:06 两次，任何 OS 启动前读出 `00000000 0000001f`）。这是"1F 不是 macOS 启动后写坏"的最强证据。
6. **漏掉 11-01 19:27 合盖自然复现**（原配置、无探针、1F）。
7. **漏掉 RTC 三点一致**（UEFI / AppleRTC B7 / PMStatusCode=31）。
8. **漏掉"Failure during sleep 的时间戳是下一次启动导入时刻"**这一口径（见 §6）。
9. **漏掉 ACPI 表来源闭环**：当前 FADT 与 Linux 成功 S3 那轮逐字节相同；DSDT 仅 15 字节差异（11×`_OSI`→`XOSI`、2×`PNLF`、1×GPIO `_STA`）；25 张 SSDT 全部有来源。总结只写了 `_PTS` 链。
10. **漏掉 `DayAlarm=0x0D` 本机启用**（与"没有闹钟在跑"直接相关）。
11. **漏掉 `ngreenSched` 的实际 5**（总结有，但没给证据链；树内有 BCS 事件 51 字段=5）。
12. **漏掉 AUX/VDD `enableVDDForAux`→void `releaseDoorbell()` 的 ABI 缺陷细节**（总结一句带过）。
13. **漏掉 KDP/双机调试状态**（Wi-Fi KDP 被证无原生收发实现；有线 SSH 通但 KDP 未资格）。
14. **漏掉 305 文件 EFI 基线 + UMaster 救援目录的一次性回退纪律**（总结只写"回退 kext"）。
15. **漏掉 `Sleep Count=0` 是"新启动"计数，不能与睡前相减**（树内多处强调）。

### 4.4 重复实验 / 停止清单问题

1. **hibernatemode 矩阵**：总结 §8.D 说"不再重复（历史已失败，今晚再次确认）"，但没引用 10-27 的 2×2。实际上 10-27 的矩阵格子并不干净（唤醒时机、显示分支不同），11-06 的"再次确认"不能替代对 10-27 那次"GUI 冻结"异常的解读。**这不是简单重复，而是两次不同症状。**
2. **`powernap/proximitywake/womp`**：树内无前次实验 → 11-06 是**首测**；把它写成"不重复"会误导后续读者以为已有历史对照。
3. **EC vendor 写**：树内无前次实验 → 11-06 是**首测**。
4. **RTC 旁路**：树内确有两轮（11-01），总结引用正确；但应补一句"两轮都是单变量、都失败、都恢复"，避免读者以为还可以再挑一个 RTC 分支重试。
5. **"不再盲目批量改 RTC/USB"**：树内已经做过 RTC 仪器（probe/reader/observer/native log）和两轮旁路，建议在总结里列出"已做过的 RTC 子项"，否则容易再次从零开始。
6. **无加速对照**：树内已经失败两次（全栈关闭、`-noig`），总结 §8.B 提出"重新设计"。方向正确，但必须写明"与旧 `-noig` 的差别是**保留原生 FB 且有可用桌面**"，否则执行者很可能第三次做出同样的无效对照。
7. **GPU PM 准入/排空**：S4（10-28）已经按这个方向试过一次。总结 §8.A 应把 S4 列为"先例与失败原因（门控未参与）"，否则会重复投入。

---

## 5. 树内找到、但 `reference/` 没有的关键结论（附文件）

> `reference/` 指 `/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/reference/`。下列条目在该目录（含 20261107 总结、20261103/05/06 交接、旧文档）中未出现，或只出现一句而无证据。

1. **早期失败签名不是 0x1F，而是 `Some drivers failed to handle setPowerState`**，设备列表为 `IGPU()`（括号内为空、未列 provider）、`PEG2(IONVMeController)`、`TXHC/XHCI`、`CNVW(AirportItlwm)`、`I2C0/I2C4(VoodooI2C)`、`HDEF()`（2026-10-24～10-26，13 次）。
   `work/asus-sleep-audit-20261030/evidence-20261101-185018/pmset-log.txt`
2. **2026-10-28 12:41 存在 `0x3405F9000000012 : Informing clients about upcoming changes panic`**——另一种睡眠期 panic 签名。
   同上。
3. **S4 PM 门控候选（`9034FDAD-…`）已于 2026-10-28 实机失败**：等待中自动重启、`sleep_calls/drained/wake_returns/reopened` 全 0、第二次测试取消、恢复 S2。
   `work/asus-sleep-handoff-20261027/current-status.json`；
   `work/sleepdiag-s4-pmgate-project/package/tests/test-20261028-010221/analysis.md`
4. **UEFI 在任何 OS 启动前读出 RTC 原始 `000000000000001f`**（10-31 13:28、20:08 两次，协议容量 256、两次读取一致）。
   `work/asus-sleep-audit-20261030/preboot-capture-v1/cases/sleep-rtc-ui-20261031-131509/after-20261031-133555/本轮采集结论.md`
   `work/asus-sleep-audit-20261030/native-rtc-log-v1/cases/pair-20261031-200257/after-20261031-202118/本轮结论.md`
5. **1F 三点一致**：UEFI RTC 原始值 / 原生 AppleRTC B7 / 根域 `PMStatusCode=31` 在同一轮完全吻合。
   同上（native-rtc-log pair）。
6. **`Failure during sleep` 的时间戳是"下一次启动导入"的时刻**，不是睡眠或复位时刻（例：10-27 10:20:22 进睡，10:20:59 新启动，10:21:14 才写 Failure）。
   `work/asus-sleep-case/S2-native-result.md` + `evidence-20261101-185018/pmset-log.txt`
7. **`DisableRtcChecksum=true` 会把 4 处校验写改成 0xFFFF 并让原生在端口 I/O 前拒绝**，所以 84～86 条 `rtcWrite(ffff)` 是预期产物，不是 RTC 故障。
   `work/asus-sleep-audit-20261030/late-entry-audit-20261031/审计结论.md`
8. **`CWDT` 确为 I/O 0x1854 的 ACPI 设备（address=6228, `_STA=15`）**，但本树**从未读取 EN/STS**。
   `work/asus-sleep-audit-20261030/preboot-capture-v1/cases/sleep-20261031-015436/ioreg-root.txt`
9. **`DayAlarm` 寄存器 = 0x0D 且在本机启用**（三份原生 AppleRTC 启动日志），"计划唤醒未到点"不能排除"睡前编程失败"。
   `work/asus-sleep-audit-20261030/rtc-alarm-boundary-audit-20261031/分析.md`
10. **ACPI 表来源闭环**：45 张当前表；FADT 与 Linux 成功 S3 逐字节相同；DSDT 仅 15 字节差异（11×`_OSI`→`XOSI`、2×`PNLF`、1×GPIO `_STA`）；25 张 SSDT 全部有来源（14 原生 + 11 注入）；`_S3={5,0,0,0}`、`_PTS→XPTS/OEMS/TPTS/NPTS/RPTS/LPTS`，LPTS 设 `SLPE`。
   `work/asus-sleep-audit-20261030/post-reset-route-audit-20261101/排查结论与下一候选边界.md`
11. **Sleep0 候选失败时伴随两次 `-v` 启动失败**，且失败启动的 DDI0 AUX 超时为 679/348（成功启动 14）、EDID offset 失败 1/1（成功 0）。
   `work/asus-sleep-audit-20261030/full-sleep-zero-v1/本轮结论.md`
12. **`hibernatemode 0` + 定制显示分支的那一格是 GUI 冻结而非自动重启**，并留下 `IGScheduler5::checkForProgress` / `IGAccelEventMachine::eventTimeout` 的 40/80 s WindowServer watchdog 栈。
   `work/asus-sleep-case/hib0-fake-evidence/analysis.md`
13. **早按键返回发生在 `Entering Sleep` 之前**（`kPMCPUAssertion` 阻止，5.25 s 后 full wake），不是 S3 内唤醒。
   `work/asus-sleep-audit-20261030/early-key-wake-observation-20261102/结论.md`
14. **S4 门控 / Sleep0 / stop-contract 的"参与未证明"三连**：S4 `sleep_calls=0`、Sleep0 无事件 56/57、stop-contract `nativeCalls=0`。失败不能排除这些机制。
   `work/asus-sleep-audit-20261030/full-sleep-zero-v1/本轮结论.md`
   `work/asus-sleep-audit-20261030/manual-sleep-stopcontract-20261103/本轮结论.md`
15. **FW idle NoDrop 是干净单变量**：`drop=0/route=1` 仍 1F。
   `work/asus-sleep-audit-20261030/fw-idle-nodrop-v1/cases/nodrop-20261031-211950/after-20261031-212612/本轮结论.md`
16. **FW idle watchdog 睡前完整冻结**（phase3/Paused、493/493 dispatch=completed、rearms 493、两次采样一致）仍 1F。
   `work/asus-sleep-audit-20261030/manual-sleep-fwquiet-20261103/本轮结论.md`
17. **AUX/VDD ABI 缺陷**：`enableVDDForAux` 被路由到 void 的 `Gen11::releaseDoorbell()`（`55 48 89 e5 5d c3`，不设 EAX），原生两个调用者会读 EAX 与 `kIOReturnTimeout` 比较；21 项精确检查 + 8 组寄存器输入复现。
   `work/asus-sleep-audit-20261030/aux-vdd-contract-audit-20261102/本轮结论.md`
18. **Wi-Fi KDP 不可用**：`AirportItlwm 2.4.0` 的 8 个调试槽全部继承 `IONetworkController` 默认桩，`sendPacket/receivePacket` 只 tail-call `IOLog`。
   `work/asus-sleep-audit-20261030/airport-kdp-audit-20261104/README.md`
19. **有线双机调试只到 SSH**：目标 192.168.5.129 / Linux 主机 192.168.5.2、100baseTX、远端无 LLDB、KDP 未资格；未保存凭证。
   `work/asus-sleep-audit-20261030/two-machine-debug-20261104/`（`current-status.json` 的 `two_machine_debug_20261104`）
20. **失败导入 33 次 vs 文档化约 20 轮**：说明实验记录不完整，不能从 case 数量推断总睡眠次数。
   `work/asus-sleep-audit-20261030/current-status.json` 的 `sleep_tests_this_audit_count_note`

---

## 6. 审计口径注意（读这批材料时最容易踩的坑）

1. **`Failure during sleep` 行 = 下一次启动的导入时间**。用它当"睡眠发生时间"会把整条时间线平移一个 POST 周期。
2. **`Entering Sleep` ≠ S3**。树内反复强调：它只是 OS 标记，之后还有 RTC 尾段、闹钟、`AcpiEnterSleepState`、SLP_EN、真实睡眠、早期恢复。
3. **`Sleep Count=0` 是新启动的计数**，不能与睡前相减得出"没执行睡眠"。
4. **`HibernateStats hibmode=0` 不是 pmset 配置**。树内同一台机器在 `hibernatemode 3` 基线下也大量出现 `hibmode=0 standbydelay*=0`，不能据此判断"当时是 hib0"。
5. **时区重复**：同一事件会以 `-0700` 和 `+0800` 两种渲染同时存在于不同归档的 `pmset-log.txt`，去重时按绝对时间。
6. **`shutdown cause 5` 全树 3564 条、全为 5**，它区分不了"正常关机 / 看门狗 / 平台复位"。
7. **`Sleep Wake Failure` 报告里的 stackshot 明确要求忽略**，它是恢复启动后 swd 采样，不是故障现场栈。
8. **`noig` 不是 `-ngreenNoMetal`**；`-ngreenNoMetal` 不是真实选项。
9. **"无加速对照"必须同时满足**：可用桌面 + 原生 FB 保留 + 无 `IONDRVFramebuffer/.Display_boot` 阻睡 + 真实进入并恢复。树内两次都不满足。
10. **本树止于 2026-11-04**。任何 11-05/11-06 的新结论（EC deepsleep、SSDT-EC-PRW、powernap 全 0、-noig 重做、v3 EC skip、3.92 s 秒表）都必须从工作区 `work/` 的对应项目另行取证，不能用本树下结论。

---

## 7. 一句话结论

这棵树的最大价值不是"又排除了几个参数"，而是留下了三条最新总结没有承接的硬事实：**(a) 失败签名曾经是 `setPowerState` 驱动 panic，之后才变成 1F；(b) 按"GPU PM 准入/排空"方向做的 S4 候选在 10-28 已经失败且门控从未参与；(c) 1F 在任何 OS 启动前就已存在于 RTC。** 在重复 11-06 的 hibernatemode/EC/powernap 路线之前，应先解释这三条，否则会把"已试过且未证明参与"的方向当成"唯一有希望的方向"再投一次。
