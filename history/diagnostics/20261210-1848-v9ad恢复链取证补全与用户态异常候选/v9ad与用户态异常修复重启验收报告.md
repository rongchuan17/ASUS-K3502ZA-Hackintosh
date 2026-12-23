# v9ad + 用户态 4.7-exfix / 4.4-exfix 重启运行态验收报告

记录时间：2026-12-10 18:56+08:00。

## 1. 验收结论

**本次重启验收全部通过（`verify_loaded.py` 43/43 项全绿，`all_passed = true`，`state = "loaded-v9ad"`；`k3502za_health_check.sh --quick` 49/49 PASS、0 WARN、0 FAIL）。**

## 2. 实机运行态核验明细

证据文件：[v9ad-verify-loaded.json](v9ad-verify-loaded.json)

| 核对项 | 实测结果 | 状态 |
|---|---|---|
| 已加载内核 | `NootedGreenK3502ZACsbFwV9ad.kext`，UUID `5FA1D262-AC5F-3608-8D6A-9F8637465D08`，`v9ad-reset-chain-diag` | PASS |
| CSB ForceWake 配对修复 | `xe-csb-pointer-install-state = 6`、`xe-csb-pointer-fw-balance = 1` | PASS |
| CCS 诊断配对修复 | `xe-ccs-gather-fw-balance = 1` | PASS |
| 恢复钩子安装态（新增持久化） | `xe-rec-on = 1`、`xe-rec-ex-on = 1`、`xe-rec-sigmask = 63`（6/6 签名全匹配） | PASS |
| 独立重置链取证环（新增） | `asus-gpu-reset-v1`（`GPR1` v1，8 槽×384B，`published=1`，`next=0`） | PASS |
| 用户态异常分支修复库 | `libv9mtlinitfix.dylib`（`49338936...`）与 `libv9hdr10sync.dylib`（`f8a3de64...`），严格签名通过 | PASS |
| 故障与恢复计数 | 8 项扩展故障计数、`recoveryCount`、原生超时、`xe-rec-resets`、`xe-gpu-reset-diag-count` 均为 `0`，无 `.gpuRestart` | PASS |
| 系统健康体检 | `PASS=49, WARN=0, FAIL=0` | PASS |

## 3. 回退保障与后续观察

- **EFI 回退**：`v9ac` / `v9x` / `v9y` 与 `config.rollback-v9ac-before-diag-v9ad-20261210.plist` 均完整保留于 EFI 与独立备份目录。
- **用户态库回退**：原版 `4.7 / 4.4` 已备份于 `rollback-4.7-4.4/`，可随时通过 `sudo python3 deploy_userlibs.py rollback` 一键还原。
- **剩余观察项**：
  - 需经过自然日用与 1–2 次自然 S0ix 睡醒确认长时稳定性；
  - 历史 RCS 803/813 初始挂起仍按证据原则保持观察态（不再臆测或盲改）；若未来再次出现真实 GPU 重置，全 64 索引首超时环（`asus-ui-timeout-v1`）+ 不被冻结的重置链环（`asus-gpu-reset-v1`）将一次性给出完整实机证据。
