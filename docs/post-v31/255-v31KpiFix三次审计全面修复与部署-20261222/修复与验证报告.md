# ASUS K3502ZA 三次深度审计全面修复与验证报告（`255` / `V32AuditFix`）

- **日期**：2026-12-22
- **审计来源**：`254-v31KpiFix-Xe与NootedGreen全面深度审计-20261222/`（首轮 `审计报告.md` + `第二轮深度审计补充报告.md` + `第三轮深度审计补充报告.md`）
- **独立工作区**：`255-v31KpiFix三次审计全面修复与部署-20261222/`（未改动 `01-当前已验证基线/`、`07-增量诊断/` 及历史归档 `246–254` 的内容与哈希）
- **当前状态**：
  - **全部 10 项组件（`NootedGreenK3502ZAV32AuditFix.kext` + 9 项用户态 GPU 组件）已完成源码修复、编译、签名、严格校验、PoC 实测与暂存（49/49 PASS）**。
  - **待用户以 `sudo` 执行安装**：当前非交互环境执行 `sudo -n id` 返回 `sudo: a password is required`，因此未强行越权写入 `/Library/GPUBundles/` 或内置 NVMe EFI (`disk0s9`)。安装脚本已全部通过 `--dry-run` 并内置完整回滚保护。
  - **已立即止险（R2-P0-3）**：已移除已知 5.49 s 启动 Panic 脚本 `252-v31独立审计缺陷修复与部署-20261221/deploy/run_efi_install.sh` 的可执行位（`-rw-r--r--`，文件内容与 SHA-256 保持不变）。

---

## 1. 成品清单与指纹

| 组件 | 产物路径 | 体积 | UUID / SHA-256 | 验签 |
|---|---|---:|---|---|
| **`NootedGreenK3502ZAV32AuditFix.kext`** | `kernel/candidate-build/NootedGreenK3502ZAV32AuditFix.kext` | kext | UUID `0476EF63-14A2-392C-8A61-CB7290A45671` / `fa2ad7e82a9495112f047b661749292c28cec47040b0079b160d79fbf91ed206` | `--deep --strict` OK |
| `libv9hdr10sync.dylib` (`v4.13`) | `stage/libv9hdr10sync.dylib` | `98,592` B | `fb84f9e5449e00aca99aa501b752a6de3c994f409eae7cd7e2fe2b9a1a6f2b75` | `--strict` OK |
| `libv9av1_autoload.dylib` (`v6.4`) | `stage/libv9av1_autoload.dylib` | `36,336` B | `357344a0b45c89de49e6aaa37ea4fd9d59c97b748b726b163b3d83dbbd91fa11` | `--strict` OK |
| `libv9mtlinitfix.dylib` (`v4.47`) | `stage/libv9mtlinitfix.dylib` | `119,808` B | `80b10c9d383538de632c3fd99b33b485e3d63323915f137bd019b6bbdc3f1619` | `--strict` OK |
| `AppleIntelTGLGraphicsMTLDriver.bundle`（仅换 `libxedrv.dylib`） | `stage/AppleIntelTGLGraphicsMTLDriver.bundle` | `97,712` B (`libxedrv`) | `3a657ee6abd499dffdafecd40c583404da317560d2a3a6745c95fa1cddbac6f9` | `--deep --strict` OK |
| `libCLVMIGCPlugin.dylib` | `stage/libCLVMIGCPlugin.dylib` | `43,904` B | `e49970329e3266a189b20de21d61fe84673ababa6a1f47cd043d20fa63f912fa` | `--strict` OK |
| `libv9h264enc.dylib` | `stage/libv9h264enc.dylib` | `133,216` B | `d742c91053987fb263148c9436809e190ca8dbd550cd18b8bec563e41d5ec413` | `--strict` OK |
| `libv9hevcenc.dylib` | `stage/libv9hevcenc.dylib` | `145,600` B | `290e403119fbf7a00b9579e8211575bac2cf93b744fe9c5e40145788eb767d80` | `--strict` OK |
| `libixdec_10bit.dylib` | `stage/libixdec_10bit.dylib` | `74,448` B | `86b8116c5b32ce64f62d77d337c9dd7098dc0e23beaf352756aee69ccefc962a` | `--strict` OK |
| `libv9vulkan_av1.dylib` | `stage/libv9vulkan_av1.dylib` | `164,320` B | `e1ce5286574c3a54612189ea417b3675c6ed0f1cd0aff16f9c2227442a0e18c2` | `--strict` OK |

---

## 2. 已落地代码修复摘要（对照三次审计编号）

### 2.1 内核 `NootedGreenK3502ZAV32AuditFix.kext` + `build.py`
- **P0-6（`GGTT[0]` 并发撕裂）**：新增文件级全局 `gGgtt0Lock` 与 `xeGgtt0WriteFlush`，保护 `initWithOptions`/`withOptions`/`v71EmrEnforcer`，改为 **HI 先于 LO** 写入并轮询 `0x101008` TLB flush，`v71EmrEnforcer` 同步校验 `HI(0)`。
- **条件 P0**：`kern_genx.cpp` 补 `break;`、检查 `setKernelWriting(true)` 返回值、边界钳位；`DisplayMergeNub.cpp` 补空指针与 `OSDynamicCast` 检查并释放 `withDictionary` 泄漏。
- **R2-P1-K1（`V139` 实机漏补 2 处 `movaps`）**：改用 `skip=0` 迭代补丁循环覆盖全部 6+4 处（包括漏补的 `0x35113`/`0x3511e`），修正 `V140` `case4_store00` 字节错字（`0x12 → 0x10`）与日志计数并清理 sticky error。
- **R3-P1-K1 & P1-K1（CCS0 ForceWake 域）**：`ASUSFwGracePolicy.hpp` 为 `eng==1`（CCS0 `0x1a000..0x23fff`）补持 `kDomBlitter` (`FORCEWAKE_GT`)；`stopGraphicsEngine` V164 读 `0x1a234`/`0x1a238` 前补持 `FORCEWAKE_BLITTER_GEN9` (`FORCEWAKE_GT`)。
- **P1-K2 / K3 / K5 / K6 / K7 / K8 / K9 / K10 / K11 / K12 / K13 / K14 / K15 / K16 / K17 / K18 / K19 / K20**：移除 `!isRealTGL` 下 `GEN9_FFSC_PERCTX_PREEMPT_CTRL` (bit 14)、BCS 停环前发 `STOP_RING`+等空闲；按域拆分 `sFbRef[4]`；`wrapIGScheduler{4,5}IsGpuIdle` 加核对 RCS/BCS `HEAD==TAIL` 与 `EXECLIST_STATUS`；`gAsusGetPortByDDI` 判空；`hwSetPowerWellStatePGE` 加 `0xffffffff` 守卫并保留其他活跃 REQ 位（保留 `0x45400` 避免未重启前黑屏风险）；修正 `_PICK_EVEN_2RANGES`；`ASUSRcsPriSched` 原子化 flags、CAS head、`advanced > span` 不误清 `0x4`；`R3-P1-K2` `xeEvalWait` 恢复 `atomicRestoreBoundBits` 收敛循环；`raWriteRegister32b` 去双重基址；`xeBootHoldRelease` 原子化+`0xffffffff` 过滤；`asusWakePlaneSurfaceWritten` 屏蔽低 12 位；`fbTimingsWorker` `arr->retain()`；`SafeForceWake` 扫描边界校验；`DYLDPatches` `V189`/`V187` 严格限定于 macOS Sonoma；`kern_green.cpp` `wfsFwRef` 消除 TOCTOU + 双采样空闲；`stolen_size{0}` 初始化与 `0xffffffff` 守卫；`kern_xepm.cpp` `xpSetMult` 有限自旋等待 `gXpOrgSetMult` 发布；`ASUSAdlpRenderWaRestore` `0x2580` 改为 `COMMAND_LEVEL (0x4)`；`V99G` 拒绝 `0xffffffff` 与越界页。
- **R2-P1-K2 / R2-P2-K1 / R2-P2-K2 / R3-P2 / R3-P3**：`xeForceWakeBeginRef` 拦 `ctx >= 15` 防撞 `FORCEWAKE_KERNEL_FALLBACK`；`ASUSGtFreqPolicy` 将 `deltaActiveNs + cappedLiveNs` 改为 `max` 并钳位 `<= elapsedNs`，`stopGraphicsEngine` 清零 `gXeEngBusyStartTick[0..5]`；`kern_patcherplus.cpp` 失败后清 sticky error；`ASUSWakeEpochTrace` 复位 `gLastBcsCsbSeq`（修复声明顺序）；`ASUSStrandedChannelDiag` 原子化 per-channel notify；`xeRecReapplyAdlpRenderWa` GT ACK 失败时不盲醒 VDBOX0/2；修正 `kern_gen11.cpp:11092` 与 `16818-16819` Gen12 CSB 解码。
- **R2-P0-5（`build.py` KPI Gate）**：升级版本 `1.32.0`，硬禁 `_mp_disable_preemption`/`_mp_enable_preemption`，同步对比 `V31KpiFix` + `V30AuditFix` + kernel + `Lilu.kext`，增设 warning 预算门禁（实测 `236 <= 250`，`added_undef_vs_v30 = ["_IOLockFree"]`，`kpi_gate_passed = true`）。

### 2.2 用户态核心库（`libxedrv`、`OpenCL`、`hdr10sync`、`mtlinitfix`、`autoload`）
- **`xe_addc_common.h`（P0-3 / R2 6/6 PoC / R3-P1-O2/O3）**：重写为 Gen12 Xe-LP **fail-closed 守卫**并记录准确位域解码器，ASan+UBSan 实测 6/6 PoC 用例全部 `patched=0 skipped=1`（从 6/6 误编译降至 **0/6**）。
- **`xe_compute_fix.h`（R2-P1-G2）**：修复 1-DW `PIPELINE_SELECT` (`0x6904`) 与 `3DSTATE_VF_STATISTICS` (`0x780b`) 步长，遇 `MI_BATCH_BUFFER_END` (`0x0a`) 立即停止，补 `0x29` `MI_LOAD_REGISTER_MEM`。
- **`libxedrv_v29.m`（P0-4 / P1-U6 / R2-P1-X3 / R3-P1-L1..L4 / R3-P2）**：`pat4==0` 仍取 `cb` 保护生命周期；`crash_handler` 改纯异步信号安全 `write()` + `_exit()`；`io_initport_wrapper` 不覆写外层 swizzle，`late()` 持 `g_v24_inst_lock`；`install_entries()`/`install_pd()` 严格幂等防无限递归；`xe_pd_tls_dtor` 清空 `t_pd_tls`；`buf_desc` 检查 7 项 macOS 26.7.1 新属性防静默丢弃；**移除未鉴权 `local.asus.gva.policy.restore.v3` 全局 Darwin 通知**；检查 `pthread_create()` 返回值。
- **`xe_clvm_igc_plugin.cpp`（R3-P1-O1 / R3-P2）**：为非线程安全的系统原版 `libCLVMIGCPlugin.dylib` 增加 `g_apple_plugin_mtx` 串行锁，并在 hook GOT 前先发布 `g_real_dlsym`。
- **`v9hdr10sync_v4_13.m`（P1-U1..U3 / R2-P1-H1）**：`flight_conflict_locked`/`calayer_conflict_locked` 跳过 `n->gpu_done`；`hook_cb_addCompletedHandler` 设 `t_in_completed_present=1`；`hook_cb_addScheduledHandler` 调 `mark_cb_gpu_done` 并 copy block；`wait_flight_conflicts` 早判 `g_is_system_compositor`/`g_live_disabled`；`enqueued CB` 先 `publish_flight` 再 `wait_flight_conflicts`。
- **`queue-candidate.m` `v4.47` + `v9depthfix.m`（P0-5 / P1-U8 / R2-P1-X1 / R2-P1-M1..M4）**：`flush_dependency_tail` 对事件依赖及混合 Managed+Private RCS 写者强制 `crit=true`；`queue_conflict_state_locked` 传 `self_cb` 防自危害误抑制；`g_odm_blocked` 延迟到 Metal 类存在后锁存；支持 `MTLStoreActionUnknown`；`wait_queue_inflight` 补回调守卫；`v9depthfix` 复用前加 `prev_use >= 32 ms` 冷却。
- **`v9av1_autoload_v6_4.c`（R2-P1-X5 / R3-P2）**：新增 `v9_env_true()` 修正 `"0"`/`""` 误判；`getprogname()` 空值 fail-closed；对齐拒绝列表（含 `com.apple.dock.extra`、`mdworker*`、`trustdFileHelper`、`CoreServicesUIAgent`、`UniversalControl`、`OnDeviceModelService`、`SecurityAgent*`、`LockScreen`）；补 `V9MTL_INITFIX_FORCE`。

### 2.3 编解码、`v9_vcs` 与 Vulkan ICD
- **`v9_vcs.c`（3 份字节完全一致 `eb02e56f816a1c60...`，P1-U16）**：校验 `out->size >= aligned`；先校验 `patches`/sideband 再写 `cmd` 与递增 `next_fence`；`outStatus != 0` 或 `outFlags & 0x20000000u` 时跳过 `vcFinishFence`。
- **HEVC/H.264 编码器（R2-P1-G1 / R2-P2 / R3-P1-E1 / R3-P1-E3）**：HEVC `VDENC_SRC_SURFACE_STATE` `0xd → 0x8`、`VDENC_REF_SURFACE_STATE` `0x3 → 0xc`；H.264 `PakChromaSubSamplingType` `0 → 1`；双编码器加 `size - 4096` 与 `0xdead0000u` 溢出/错误检测；`b_invalidate()` 清零 `s->session`。
- **`ixdec_vt.c`（P1-U12 / R3-P1-D6）**：`d_finishDelayed` 与 `drain` 防止队列满死循环；`b_invalidate` 清 `s->session = NULL` 与 `s->npend = 0`。
- **`v9_avp_gen12.cpp`（R2-P0-1 / R3-P1-D1..D5 / P1-U15）**：将 `s->off_seg_r`/`s->off_seg_w` 正确绑定至 `Av1SegmentIdReadBufferAddress`（DW33..34）与 `Av1SegmentIdWriteBufferAddress`（DW36..37）（移除错填的 DW176..177）；`AVP_PIC_STATE::DW4` 置位 `SegmentIdBufferStreamIn/OutEnableFlag`（bit 12/13）；`SegmentBlockSkipFlag`/`GlobalmvFlag` 改读 `FeatureEnabled[i]` bit 6/7；末 tile 必发 flush+wait；校验位深/4:2:0 子采样、帧尺寸、tile offset/size、`coded_denom`（`0..7`）、`order_hint_bits_minus_1`（`<= 7`）。
- **`v9_vk_icd.cpp`（P1-U13 / P1-U14 / R3-P1-D7..D10）**：新增 `V9Device::sessions` 注册表，`v9_vkDestroyImage` 销毁前自动清空所有会话的 `prev_refs[slot].img` 消除裸指针 UAF；`vkBindBufferMemory`/`vkBindImageMemory2` 校验边界并从 `size` 扣除 `off`；`vkQueueSubmit2` 仅在 `VK_SUCCESS` 下单调推进 timeline semaphore 与 fence；`vkCreateVideoSessionKHR` 严格限制仅接受 AV1/VP9 解码并判空；`vkGetBufferDeviceAddress` 不再泄露宿主机堆指针。

### 2.4 部署、验收与 OTA v5.1 套件
- `deploy/install_v32_userland.py`：移除假门禁 `gpu_bundle_is_path_trusted`，强制磁盘 `>= 2 GB`、`fsync`、原子替换、组回滚、真实 `codesign --verify --strict` + SHA-256 + `root:wheel`、`cvmsServ` 退出码检查。
- `deploy/deploy_v32_efi.py`：严格锁定内置 NVMe EFI `DiskUUID=9C84351A-...` / `VolumeUUID=2B12A68D-...`（禁外置 U 盘），备份 `config.before-v32auditfix-20261222.plist`，自动清理已知 panic 残留 `NootedGreenK3502ZAV31AuditFix.kext`。
- `tools/k3502za_ota_restore_v5_1.sh` + `tools/verify_files_v5_1.py`：修复 UTF-8/中文路径跳过 `codesign` 缺陷，原子替换+回滚，输出伴随组件清单。
- `tests/verify_fixes_strict.py`：零假绿严格校验（**49/49 PASS**，含 ASan+UBSan PoC）。

---

## 3. 一键部署与回滚命令（需用户 `sudo` 密码）

```sh
# 1) 部署 9 项用户态 GPU 组件（支持即时生效，新启动应用立即可用）
bash 255-v31KpiFix三次审计全面修复与部署-20261222/deploy/run_userland_apply.sh

# 2) 部署 NootedGreenK3502ZAV32AuditFix.kext 到内置 NVMe EFI（disk0s9，重启后生效）
bash 255-v31KpiFix三次审计全面修复与部署-20261222/deploy/run_efi_install.sh

# 3) 重启后验证运行态与各项计数（建议配合 7h 长稳与 S0ix 睡醒验收后再晋升 01-当前已验证基线/）

# 如需独立回滚：
bash 255-v31KpiFix三次审计全面修复与部署-20261222/deploy/run_userland_rollback.sh
bash 255-v31KpiFix三次审计全面修复与部署-20261222/deploy/run_efi_rollback.sh
```

---

## 4. 需人工确认的后续项（本轮不擅自更改系统外设/存档/凭据）

1. **磁盘空间**：`/System/Volumes/Data` 当前仅剩 **5.74 GB**（94%），建议人工评估清理非关键缓存/大文件，目标恢复至 ≥15–20 GiB（切勿误删 `07-增量诊断/` 历史回退快照）。
2. **伴随组件与系统安全项（需独立构建/重启与风险决策）**：
   - `K3502ZALVPass`（`R2-P0-2`）：建议将宽泛目录前缀收窄至精确 CDHash/文件白名单并排查 `HookCase.kext` 必要性。
   - `/usr/local/lib/pam/pam_ft9366.so`（`R3-P2-S1`）：实机存在与基线哈希漂移（Nov 29 重建版），建议核实来源后补归档。
   - `com.crystalidea.macsfancontrol.smcwrite`（`R3-P2-S2`）：实机存在，与自研 `AsusK35FanControl` 并存，建议确认是否停用卸载。
   - `fan_daemon.m`（`0666` socket 改 `0660 root:admin`）、`kbl_helper`、`/tmp/k3502za-power-profile-disable` 无特权开关、`K3502ZABacklight`、`S0ixStandby`、`K3502ZAPS2Guard`、`BTLEAdvFixup`、`VoodooGPIO`、`TGLDmic`：待独立周期逐项源码构建、测试与部署。
   - `AppleIntelTGLGraphicsGLDriver.bundle` 与 `AppleIntelGraphicsShared.bundle`：`verify_files_v5_1.py` 实测确认旧签名 `CSSMERR_TP_NOT_TRUSTED`（与 R2-P1-B1 一致）。
3. **基线晋升与外置 U 盘**：待执行上述 `sudo` 部署并完成重启 + S0ix 验收后，再晋升 `01-当前已验证基线/` 并同步外置应急 U 盘（当前仍为 v28）。
