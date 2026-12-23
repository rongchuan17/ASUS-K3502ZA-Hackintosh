# v9ac 重启运行态严格验收报告

记录时间：2026-12-10 18:36+08:00。

## 1. 验收结论

**`v9ac` 重启运行态严格验收全部通过（`all_passed = true`，`state = "loaded-v9ac"`；全系统健康体检 `PASS=49, WARN=0, FAIL=0`）。**

最关键的实机证据：本次重启后，`v9ac` 不仅首次将 CSB 补丁安装状态推进至 **`state = 6`** 且启用 **`xe-csb-pointer-fw-balance = 1`**，而且**在本次真实启动过程中已经实机命中并拦截了 1 次 HWS 模式下的多余 ForceWake 释放**（`xe-csb-pointer-hws-skips = 1`、`last-mode = 1`、`last-flags = 64`、`mmio-releases = 0`），同时保持 `xe-fw-underflow = 0`、`xe-fw-leakdrops = 0`、`xe-fw-count = 0`、`recoveryCount = 0`。

## 2. 核验明细

证据文件：[v9ac-verify-loaded.json](v9ac-verify-loaded.json)

| 核对项 | 实测结果 | 状态 |
|---|---|---|
| 已加载内核 UUID | `3B7277B2-E291-3DDF-B2EC-5B9EC1477D4E`（`v9ac`） | PASS |
| 构建标记 | `v9ac-csb-lookup-overload-fix` | PASS |
| CSB 补丁安装状态 | `xe-csb-pointer-install-state = 6`、`xe-csb-pointer-fw-balance = 1` | PASS |
| CSB 实机分支命中 | `hws-skips = 1`、`mmio-releases = 0`、`last-mode = 1 (HWS)`、`last-flags = 64` | 实机已命中 |
| CCS 诊断配对修复 | `xe-ccs-gather-fw-balance = 1`、`fix-calls = 0` | PASS（分支尚未实机触发） |
| 8 项扩展故障计数 | 全部为 `0`（含 `fwack-timeouts` / `fw-underflow` / `fw-leakdrops` / `bcs` / `ccs` / `csb-invalid-bank`） | PASS |
| GPU 恢复与超时 | `recoveryCount = 0`、`native_timeout_count = 0`、首故障环未冻结、无新增 `.gpuRestart` | PASS |
| 用户态图形库 | `mtl4.7`（`684541af...`）与 `HDR4.4`（`1fae6694...`）哈希与严格签名未变 | PASS |
| 全系统健康体检 (`--quick`) | `PASS=49, WARN=0, FAIL=0`（11 项定制 kext、全部用户态库、5 项 LaunchDaemon、6 项 LaunchAgent 全在线） | PASS |

## 3. 边界与后续观察

- **已闭环**：
  - `CCS` 诊断分支 ForceWake 配对修复（`v9y` 起生效）；
  - `CSB` 无效指针退出分支 ForceWake 配对修复（`v9ac` 彻底修复 `LookupPatchPlus` 模板重载陷阱与 41 字节精确起点边界后正式生效，且已实机拦截 1 次 HWS 多余释放）。
- **待自然使用与睡醒观察**：
  - `v9ac` 的自然 S0ix 睡醒与长时日用稳定性仍待自然观察（不主动触发强制压力或人为重置）。
- **继续保留为 open 的事项**：
  - 历史 RCS 803/813 初始挂起根因与 sibling 重放链仍保持 open（不将本次 CSB 修复生效等同于 RCS 首因已彻底消除）；此前在 [安装与RCS取证缺口复核报告.md](../20261210-180742-v9ab安装与RCS恢复链推进/安装与RCS取证缺口复核报告.md) 梳理的 3 处只读取证盲区可按需在后续独立分支补齐。
