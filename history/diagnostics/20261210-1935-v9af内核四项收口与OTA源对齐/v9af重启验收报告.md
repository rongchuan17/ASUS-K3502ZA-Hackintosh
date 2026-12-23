# v9af 内核四项收口与 OTA 复原脚本 v4 重启验收报告

记录时间：2026-12-10 19:47+08:00。

## 1. 验收结论

**`v9af` 重启运行态严格验收全部通过（`verify_loaded.py` 46/46 项全绿，`all_passed = true`，`state = "loaded-v9af"`；全系统健康体检 `PASS=49, WARN=0, FAIL=0`；`k3502za_ota_restore.sh` v4 只读预检 100% `[OK]` 零漂移）。**

## 2. 关键实机证据

证据文件：[v9af-verify-loaded.json](v9af-verify-loaded.json)、[ota-v4-dry-run.stdout](ota-v4-dry-run.stdout)

| 核对项 | 实测结果 | 状态 |
|---|---|---|
| 已加载内核 | `NootedGreenK3502ZACsbFwV9af.kext`，UUID `F0238EA4-7001-3CFE-9E58-35F6BE0A0D5F`，`v9af-gdrst-wa-ccs-complete` | PASS |
| **CCS0 `RING_PSMI_CTL` (`0x1a050`) 实机回读** | `xe-v9af-ccs-psmi = 4240`（**`0x00001090`** = `0x1080 \| 0x10`，`Wa_1607297627` 首次在 CCS0 实机生效，与 RCS0/BCS0 完全对齐） | **实机证实生效** |
| **`GDRST` 后 `v9p` + `CCS0` WA 自动重刷** | `xe-rec-wa-reapply-on = 1`、`xe-rec-wa-reapplies = 0`（应急开关 `-ngreennorecwa`） | PASS |
| **CCS0 `0x1a000` 看门狗与切换防丢包保护** | `xeFwIdleWorker` 已纳入 `xeEngIdle(0x1a000)`；`xeEngineBase` 已纳入 `case 1: return 0x1a000`（启用 ADL-P `0x40000000` 切换等待） | PASS |
| **中断/提交热路径分配竞态消除** | 编译产物反汇编确认 `xeS5Push` / `xeCs5Submit` 内 `0` 次 `thread_call_allocate`；`gCs5Obj[8]` 无锁原子 CAS 注册 | PASS |
| CSB / CCS / PendingBank 重放修复 | `xe-csb-pointer-install-state = 6`、`xe-csb-pointer-fw-balance = 1`、`xe-ccs-gather-fw-balance = 1`、`xe-rec-pend-fix-on = 1` | PASS |
| 恢复钩子与独立重置取证环 | `xe-rec-on = 1`、`xe-rec-ex-on = 1`、`xe-rec-sigmask = 63`、`asus-gpu-reset-v1`（`GPR1`）在线且 `next = 0` | PASS |
| 用户态同步库与 OTA v4 对齐 | `4.7-exfix`（`49338936...`）与 `4.4-exfix`（`f8a3de64...`）严格签名通过；[k3502za_ota_restore.sh](k3502za_ota_restore.sh) v4 `--dry-run` 全量 `[OK]` | PASS |
| 故障计数基线 | 全部 8 项扩展故障计数、`recoveryCount`、原生超时计数均为 `0`，无新增 `.gpuRestart` | PASS |
