# ForbiddenItlwm 热点卡掉与重连超时排查与修复记录

- **日期**：2026-11-20
- **系统环境**：macOS 26.7.1（Build `25G241`，x86_64）
- **无线网卡**：Intel AX211 CNVi（`CNVW@14,3`，固件 `iwlwifi-so-a0-gf-a0-68.ucode`，接口 `en1`）
- **引导分区**：`disk0s10`（OpenCore `EFI/OC`，`disk0s1` 为 Windows EFI）
- **驱动项目**：https://github.com/retropineaple/ForbiddenItlwm

---

## 一、问题现象

连接 iPhone 个人热点时出现多次无端掉线/卡住，唤醒后长时间（5~6 分钟）无法重新连接，期间手动开关 Wi-Fi 多次才恢复。

---

## 二、排查过程与根因分析

通过 `log show`（`airportd`、`kernel`、`corecapture` WCL 状态机）、`pmset -g log`、`ioreg` 遥测及 `ForbiddenItlwm` 源码核对，定位到以下 3 个叠加原因：

### 1. Instant Hotspot（BLE 自动唤醒热点）超时死循环（主因）
- `airportd` 日志记录了两次长达 5~6 分钟的重连卡死：
  - `13:47:15 ~ 13:53:25`（约 6 分钟）
  - `15:27:00 ~ 15:32:32`（约 5 分 30 秒）
- 期间系统反复触发 `auto_instant_hotspot`，尝试通过蓝牙 LE（Rapport / Sharing）连接并唤醒 `容川的iPhone` 热点，**每次均在 20~25 秒后超时失败**（每轮重试 2 次耗时 40~48 秒）：
  - `RPErrorDomain Code=-71143 "kNetworkErr (BLE client connect timeout)"`
  - 偶发 `BLE cnx error / Read EOF (-6753)`
- BLE 超时循环阻塞了正常扫描（38 信道扫描被拖到 31~36 秒），甚至在 `15:30:05` 已扫到 2.4GHz 频道 6 的热点（`rssi=-33`）时，仍被 `airportd` 标为 `deferrable` 并继续回退到 BLE 超时循环；直到 `15:32:26` iPhone 在 5GHz 频道 149 正常广播后，才作为普通加密 Wi-Fi 在 4 秒内完成关联。
- **上游状态**：`ForbiddenItlwm` 官方已明确标注 Instant Hotspot 尚未支持（Issues `#39`、`#40`，排在 `docs/ROADMAP.md` 的 `Later` 阶段）。原因是 `BTLEAdvFixup` 目前仅补丁了 `bluetoothd` 的 4 处基础路径（`advertising`、`scanning`、`randomAddress`、`extendedConnection`），尚未完整适配 Intel 蓝牙在 Instant Hotspot 下的 BLE 客户端连接与后续 L2CAP 链路。

### 2. 当前驱动版本过旧（`0.5.4-beta.2`），缺少 `0.6.0-beta.2` 的关键修复
- 升级前 `ioreg` 显示运行版本为 `forbidden-0.5.4-beta.2` + `BTLEAdvFixup 0.9.1`。
- `0.6.0-beta.1` / `0.6.0-beta.2` 修复了以下直接命中的缺陷：
  1. **休眠/断开后扫描被拒绝（#20, #63，`0.6.0-beta.1` 修复）**：日志中每次唤醒或断开后（`13:29`、`13:47`、`14:07`、`14:12`、`14:16`、`14:17`、`14:22`、`15:27`）均连续出现 `APPLE80211_IOC_WCL_SCAN_REQ res=0xe00002d8`（`kIOReturnNotReady`）；旧版在后台扫描被打断后容易留下忙标志导致后续扫描全部被拒，且离网时不通知 AP，必须手动开关 Wi-Fi 才能恢复。
  2. **密集 Wi-Fi 环境扫描缓存挤掉目标网络（#69，`0.6.0-beta.2` 修复）**：当前位置附近有 **90~91 个 Wi-Fi 网络**（`Scan SUCCEEDED results=90/91`），旧版在扫描缓存满时会把目标热点挤出缓存，导致无法关联。
  3. **AWDL 共存稳定性与蓝牙补丁（PR #12 / #68 / `BTLEAdvFixup 0.9.3`）**：修复 Wi-Fi 重连时 AWDL 监听器竞态、44/149 频道跳变断流，以及 `BTLEAdvFixup 0.9.1` 的事件管道挂起隐患。

### 3. `boot-args` 长度逼近上限 & 2.4GHz 跨频段共存
- 实测当前 `nvram boot-args` 长度为 **1004 字节**（57 个参数），而 macOS XNU 的 `BOOT_LINE_LENGTH` 缓冲上限为 **1024 字节**（有效上限 **1023 字符**），仅剩 **19 字节**余量，**不可直接追加过多新参数**，否则会导致启动参数被截断。
- 经 `pmset -g log` 核对，`13:20`、`13:31`、`14:07:29`、`14:09`、`14:14`、`14:17`、`14:18`、`14:23` 的断开均为正常休眠；但 `14:07:51` 有一次非休眠异常掉线（`apple80211 reason=3`），当时热点工作在 2.4GHz 频道 6，而 AWDL 监听器在 5GHz 频道 149 跨频段分时复用。

---

## 三、已执行的修复措施

### 1. 备份原有 EFI 配置与 kext
备份目录：`/Users/a123456/Documents/ForbiddenItlwm-backup-0.5.4-beta.2-20261120/`
- `ForbiddenItlwm.kext`（`0.5.4`）
- `BTLEAdvFixup.kext`（`0.9.1`）
- `config.plist`

### 2. 升级 kext 至官方 `v0.6.0-beta.2`（Tahoe）
下载与解压目录：`/Users/a123456/Documents/ForbiddenItlwm-0.6.0-beta.2-Tahoe/`

- **压缩包 SHA-256（与官方 `SHA256SUMS.txt` 完全一致）**：
  - `ForbiddenItlwm-0.6.0-beta.2-Tahoe.zip`: `27c99238c20927e41e706ebc7e28eaab61b0f1321aa11c2b9379c65ff5879f66`
  - `BTLEAdvFixup-0.9.3-Tahoe.zip`: `d63bb5a5eae5931934ceffaa0a26789b8cae091e31f59fd4b844383ad1d68ae9`
- **已替换到 `disk0s10`（`EFI/OC/Kexts/`）并核验二进制 SHA-256 一致**：
  - `ForbiddenItlwm.kext`：`0.5.4` → **`0.6.0`（`forbidden-0.6.0-beta.2`）**
    - 二进制 SHA-256：`989cf17a2a549a6b947ca012f2e4fd6ce1dbfc87399dd2af7c0016961f97d863`
  - `BTLEAdvFixup.kext`：`0.9.1` → **`0.9.3`**
    - 二进制 SHA-256：`5cd48faa2220b65cd949ebd38b042a958438af4d9e19bd8c642557c4aa70ffd1`
- **`config.plist`**：保持不变，`boot-args` 维持 **1004 / 1023 字节**不超限。

### 3. macOS 热点使用设置建议
- **系统设置 → 无线局域网（Wi-Fi）→ 询问是否加入热点** 设为 **“从不”（Never）**，彻底避免触发未支持的 BLE Instant Hotspot 超时循环。
- 连接 iPhone 热点时，先在手机端打开个人热点，再在 Mac 的 Wi-Fi 列表中作为普通加密 Wi-Fi 连接（优先使用 5GHz）。

---

## 四、重启后验证结果（2026-11-20 16:24）

| 项目 | 验证结果 |
| --- | --- |
| `ItlwmAWDLInterfaceBuild` | `forbidden-0.6.0-beta.2` |
| `ItlwmAWDLBuildCheck` / `MiState` | `verified` / `on` |
| `BTLEAdvFixup` | `HookRouted = 1`，`EventPipes = 1`，`PipeHooks = 5` |
| `ItlwmScanStats` | `req=31 ok=31 badarg=0 notready=0 busy=0/0/0/0 timeout=0 beacons=854` |
| `ITLAWDLCoex` | `Added = Yes`，`Channel = 149`，`OwnWidth = 80`，`CountryLearned = Yes`，`Moves = 0`，`AddsAfterRestart = 0`，`Broken = No`，`TxSubmitErrors = 0` |
| `en1` 状态 | `status: active`（IPv4 `172.20.10.2` + IPv6 正常） |

---

## 五、回滚与后续备忘

- **如需回滚**：挂载 `disk0s10`，将 `/Users/a123456/Documents/ForbiddenItlwm-backup-0.5.4-beta.2-20261120/` 下的两个 `.kext` 拷回 `EFI/OC/Kexts/` 覆盖即可。
- **若后续在 2.4GHz 热点下仍偶发掉线**：可在清理掉部分旧调试 `boot-args`（确保总长 ≤ 1023 字节）后，测试加入 `-itlawdlsameband`（让 AWDL 在 2.4GHz Wi-Fi 下停留在频道 6，避免跨频段切换）。
- **常用诊断命令**：
  ```bash
  ioreg -l -w0 | grep -E '"ItlwmAWDL(InterfaceBuild|BuildCheck|MiState)"|"BTLEAdv(HookRouted|EventPipes)"|"ItlwmScan(Stats|Last)"|"ITLAWDLCoex(Added|Channel|OwnWidth|Moves|AddsAfterRestart|Broken)"'
  ```
