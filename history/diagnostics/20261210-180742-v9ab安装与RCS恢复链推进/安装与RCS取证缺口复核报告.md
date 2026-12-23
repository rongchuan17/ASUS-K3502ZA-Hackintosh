# v9ab EFI 安装回读收口与 RCS 恢复链取证缺口复核

记录时间：2026-12-10 18:20+08:00（接续 Codex 会话「全面排查显卡驱动隐患 (3)」在 18:08:54 因额度耗尽中断时的后续工作）。

## 1. v9ab 安装与独立回读结果（已完成，待用户正常重启生效）

18:07:42 启动的管理员授权安装流程已于 **18:11:47–18:11:59** 全部执行完成，两个独立进程退出码均为 `0`：

- **EFI 写入（`deploy_efi.py apply`）**：退出码 `0`（详见 [install.stdout](install.stdout)、[install-process.json](install-process.json)）
  - 分区 UUID：`9C84351A-3C37-40DE-897C-8AA97861A58B`（`disk0s10`）
  - `config.plist` SHA-256：`fd3cfa86caa6b0fe35be0d8a5fbe2446e82aeb266adc346f192e547df18dc9e9` → `2ee953cc47e1d29d8c3b85cd1fd3203d9a79dbc1e6ef1a1ddf990851d4e6c979`
  - 生效显卡驱动：`NootedGreenK3502ZACsbFwV9ab.kext`（UUID `92AB626C-E9EE-35A2-A1BF-77F966CDEAAD`，二进制 SHA-256 `8fb38be62bbcdf8de654a2038e3a3bb2964c909c039abf12d20adec21612f008`）
  - `boot-args` 未改动，启用 kext 仍为 `36` 项，未触发自动重启。
- **独立回读验证（`verify_efi.py`）**：退出码 `0`，`all_passed = true`（详见 [independent-readback.stdout](independent-readback.stdout)、[independent-readback-process.json](independent-readback-process.json)）
  - `EFI_exact_candidate_config = true`
  - `new_bundle_full_manifest = true`
  - `old_config_retained = true`、`v9aa_retained_on_EFI = true`、`independent_v9aa_copy = true`
  - `v9x_additional_rollback_retained = true`、`v9y_additional_rollback_retained = true`
  - `mtl47_HDR44_unchanged = true`

## 2. 当前运行态核对（18:20:17，未重启，仍在 v9aa）

- 当前启动时间：`2026-12-10 17:30:44`（尚未重启进入 `v9ab`）
- 当前加载内核：`com.StezzaPilot.NootedGreen (1.0.0)` UUID `DB57D245-5845-3934-89E9-2A38CC8B8A0A`（`v9aa`）
  - `xe-csb-pointer-install-state = 5`、`xe-csb-pointer-fw-balance = 0`（符合 `v9aa` 已知状态）
  - `xe-ccs-gather-fw-balance = 1`、`xe-ccs-gather-fw-fix-calls = 0`
  - 全部 8 项故障计数、`recoveryCount`、原生超时计数均为 `0`，首故障环未冻结
- 用户态图形库保持未变（与 `expected-runtime.json` 一致）：
  - `libv9mtlinitfix.dylib`（4.7）：`684541af3c788f89c307f35fe0f91cf399d256e88581ed3474a7b1cf8d22d4a6`
  - `libv9hdr10sync.dylib`（4.4）：`1fae66940f197a67351b1bd66ec0fb7505831260349cacd2c2e7e3953a8e9a68`

## 3. RCS 恢复链取证缺口复核结论

针对上一轮中断前正在排查的 `xe-rec-*` 与 `ASUSUiTimeoutDiag` / `ASUSWakeSourceTrace` 链路，经核对 `revision-v9ab/source/kern_gen11.cpp`（L14934–14964、L16820–16978）与 `ASUSUiTimeoutDiag.hpp`（L133–163），确认存在 **3 处明确的取证盲区**（均为只读诊断缺口，当前不修改已安装并回读通过的 `v9ab`）：

1. **`xe-rec-*` 在无 reset 启动期完全缺失，无法从 IORegistry 确认恢复钩子安装态**：
   - `xe-rec-resets` / `sibrestores` / `sibreplays` / `ownfix` / `last` / `exfix` / `rcu` 仅在 `xeRecResetGraphicsEngine()` 实际触发 GPU reset 后才写入 `IntelAccelerator`（L16906–16912），未纳入每秒定期发布（L14934–14964）。
   - 启动期 `xeGpuRecInstall()` 仅向 4096 条共用环写入一条 `event=50`（L16975），而该环实测仅保留 `0.2–4.3 s`，很快被覆盖，导致正常启动后 IORegistry 中无法离线核验 `gRecOn` / `gRecExOn` / `sigMask`。
2. **首超时即冻结共用环，导致 `resetGraphicsEngine` 与 sibling 重放阶段事件被丢弃**：
   - `ASUSUiTimeoutDiag::timeout()` 在调用原生 `eventTimeout` 之前即冻结 `ASUSWakeSourceTrace::buffer`（`ASUSUiTimeoutDiag.hpp:152`），虽保护了超时前的现场，但后续 `asusBcsOriginalReset` 内的 `event=40/41` 以及 reset 期间的任何 `asusBcsEvent` 均因已冻结而不再写入共用环。
3. **sibling `processGPUReset` 调用前后缺少 bank/slot 实态快照**：
   - `xeRecResetGraphicsEngine()` 在 L16892 调用 `gRecS5Proc(sched, sib, nullptr)` 时，仅累加 `gRecSibReplays` 并记录 `snap[0]`/`sibHws`，未采集 sibling streamer 的 `current` bank、`slots[0..3]`（EL0/EL1 占用及 pending bank 队列状态）与 `progress`。
   - `ASUSUiTimeoutDiag::active()` 仅在超时引擎自身的 `getActiveContexts` 内采集超时引擎的 `Active` 快照，不能证明真实事故时 sibling 的 current EL0 是否为空以及 pending bank 是否被遗漏。

## 4. 下一步操作（等待用户正常重启）

1. **请先正常重启一次**（不自动触发重启），让已写入并回读通过的 `v9ab` 生效。
2. 重启进入桌面后，执行严格运行态核验：
   ```bash
   python3 "07-增量诊断/20261210-175109-v9aa重启验收与恢复链复审/revision-v9ab/deployment/verify_loaded.py"
   ```
   核对关键门槛：
   - 加载 UUID 为 `92AB626C-E9EE-35A2-A1BF-77F966CDEAAD`
   - `asus-bcs-wake-source-build = v9ab-csb-exact-start-lookup`
   - `xe-csb-pointer-install-state = 6`、`xe-csb-pointer-fw-balance = 1`
   - `xe-ccs-gather-fw-balance = 1`，全部 8 项故障计数与 `recoveryCount = 0`
   - `mtl4.7` / `HDR4.4` 哈希与签名不变
3. `v9ab` 重启门槛全绿后，再按顺序做有限应用/GPU 验收与自然睡醒观察；若后续仍需进一步锁定 RCS 初始挂起与 sibling 重放链，再基于上述 3 处取证盲区设计最小只读诊断补全（不伪造 stamp、不改写队列游标）。
