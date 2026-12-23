# RCS 历史复发与恢复边界复核

日期：2026-12-10。状态：历史分类和两项误判已纠正；初始挂起根因未闭环。用户已同意继续超过 45 分钟的 RCS 根因及恢复锁链调查。需要管理员密码或重启而用户未执行的步骤暂挂，继续独立分析。

## 结论及影响

当前证据至少包含两种 RCS 故障形态，不能用同一个“EU 死锁”结论解释全部。最新 14:58 事故与 12 月 5 日凌晨事故同属“有效 DSS 已完成、RCS 环仍有待处理字节”的快照类型。早先六份报告则存在未完成的流水线或执行单元。该分类描述采样时的状态，不把重置后的状态当成初始原因。

历史记录中的 `0x61040001 = PIPELINE_SELECT` 是错误标注。按完整头字段，它属于 `GPGPU_CSR_BASE_ADDRESS`；`PIPELINE_SELECT` 的头为 `0x6904xxxx`。两者 subtype 不同，不能忽略这几位。新解码器保留原值、明确 subtype，并写入单独的派生 JSON，原报告和旧结论原文均保留。[Linux Xe 指令定义](https://codebrowser.dev/linux/linux/drivers/gpu/drm/xe/instructions/xe_gfxpipe_commands.h.html)

这使上下文恢复/命令流切换成为需要核对的方向，但 **IPEHR 是最后指令头记录，不能仅凭它证明该指令自身卡死、CSR 地址错误或抢占机制就是根因**。TGL PRM 也将这个三 DWORD 命令列在寄存器上下文中，故需要区分上下文恢复命令与普通应用批次指令。[Intel TGL Render Engine PRM，第 55 页起](https://cdrdv2-public.intel.com/703063/intel-gfx-prm-osrc-tgl-vol-09-render-engine.pdf#page=58)

## 本机历史样本

枚举本机保留的 35 份原生 gpuRestart，提取其中 8 份 RCS 803/813 报告，逐一对照原始 SHA-256、环指针、INSTDONE 及实际 5 个启用 DSS。第 6 个熔断 DSS 的零值不计为有效 EU 忙碌证据。

| 时间 | 应用 | Signature | IPEHR 解码 | 环待处理字节 | 有效 DSS 采样 |
|---|---|---:|---|---:|---|
| 12-03 13:44:27 | WindowServer | 813 | 3DPRIMITIVE | 152 | 存在未完成 |
| 12-03 21:32:02 | WindowServer | 813 | PIPE_CONTROL | 152 | 存在未完成 |
| 12-05 00:05:51 | Microsoft Edge H | 803 | GPGPU_CSR_BASE_ADDRESS | 264 | 5 个 ROW 均完成 |
| 12-10 11:50:25 | WindowServer | 813 | PIPE_CONTROL | 152 | 存在未完成 |
| 12-10 11:51:56 | WindowServer | 813 | PIPE_CONTROL | 344 | 存在未完成 |
| 12-10 11:53:13 | WindowServer | 813 | PIPE_CONTROL | 368 | 存在未完成 |
| 12-10 11:58:49 | com.apple.dock.extra | 813 | PIPE_CONTROL | 152 | 存在未完成 |
| 12-10 14:58:07 | WindowServer | 803 | GPGPU_CSR_BASE_ADDRESS | 264 | 5 个 ROW 均完成 |

环大小均为 32768 字节；待处理量由去掉 wrap 等标志后的 head/tail 计算，不能据单个采样断言停滞持续了多久。原始寄存器保存在 [RCS-raw-comparison.json](rcs-recurrence/RCS-raw-comparison.json)，新分类见 [RCS-decoded-history.json](rcs-recurrence/RCS-decoded-history.json)，可运行 [decode_history.py](rcs-recurrence/decode_history.py) 重建。

当前 803 的 ACTHD 为 `0x0a000140`，INSTDONE 为 `0xffdffffe`，INSTDONE_CS 与 5 个有效 ROW/SAMPLER 都为 `0xffffffff`。原生报告把部分 enable 位解释为“主环未启用”，但 RING_CTRL 的真实 enable 位为 1，因此不能直接复用这句跨代诊断文案。

## 与既有修复逐项对照

1. 旧 Blit 初始化问题曾出现 `0x2084=0x46 / 0x7004=0x40`；这 8 份 RCS 报告均为 `0x346 / 0x50`。旧指纹在这些样本里缺席，不能据此再次宣称同一初始化修复能解决最新事故。
2. 早期单 EL 限制、current/pending 槽检查与严格 evalWait/evalWork 筛选已经存在。没有证据支持直接取消它们，也没有把 CCS 盲目纳入 CPU 串行等待：后续提交可能恰好是当前 GPU 等待的生产者。
3. 最新原生超时先记录 RCS index 1，再有 index 17/CCS index 28。旧首故障缓冲只冻结 24..35，缺失更早的 RCS 状态；v9y 已将首故障覆盖扩至全部 64 个索引，并增加已读取 CSB 原始/转换值的记录。该候选已写入 EFI，尚待用户重启加载。
4. 原生 CCS gather 诊断分支没有填充真实 CCS 环寄存器，原报告 CCS 全零不能用来证明硬件 CCS 被关闭。ForceWake 引用不配对则已独立修正，见 [CCS 修复记录](01-CCS缺陷修复记录.md)。
5. 最近 BCS index 32 的提交与返回值一致，直接 BCS 等待超时为 0。不能将此次全部归为 BCS 先挂；早先真实 BCS 信号量超时仍作为独立历史事故保留。

## 恢复调用不等于重放成功

本次故障现场 `xe-rec-resets=1 / sibrestores=1 / sibreplays=1 / exfix=1`，说明钩子确实运行过。不存在“恢复钩子根本未安装”的证据。

对本机实际 AppleIntelTGLGraphics 二进制（SHA-256 `1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2`）做了两层核对：

- `IGScheduler5::processGPUReset` 在 `0x380d8` 仅按 engine 选 streamer，完全忽略 ctx 参数。因此 sibling 调用传 NULL 本身不是已证实的错误。
- `IGHardwareCommandStreamer5::processGPUReset` 在 `0x3a396` 先清 CSB head，然后检查当前 bank 的 EL0；EL0 为空时直接返回，不检查另一个 pending bank，不提交 ELSP，也不重放 stamp。

第二点已用 **原生完整函数 420 字节的静态 CPU 克隆**复现：外部直接调用全部绑定失败即中止的 CPU stub；仅测试 current EL0 为空的原生分支，覆盖两个 current bank、pending 有/无、当前 EL1 有/无，共 8 组。每组只改变两个 CSB head，其余 RAM 和 pending 元素全部保持原样。ASan/UBSan 通过，实际 GPU MMIO 和 GPU 提交均为 0。[验证回执](rcs-recurrence/native-reset-empty-qualification.json)、[二进制来源](rcs-recurrence/native-reset-clone-provenance.json)、[CPU 测试](rcs-recurrence/test_native_reset_empty.cpp)

这解释了为什么不能用 `sibreplays` 计数作为“工作已重放”验收。**尚未证明真实事故当时 sibling 当前 EL0 恰好为空**；旧冻结范围遗漏了 RCS 最早事件，不能把模型分支直接当作已发生事实。修复前必须有 current/pending 所有权、实际提交及完成回执，避免对错误上下文重放或重复释放资源。

## 外部交叉核对

截至本次查询，公开 issue 中存在不同硬件上的相似 IPEHR/ACTHD、停滞及 teardown 锁链，并且多种 workaround 试验仍未得到统一根因。这只能支持问题形态并非本机特有；其硬件、驱动分支、参数和试验样本不同，不能照搬其参数或视作本机修复已完成。[WhateverXe issue 239](https://github.com/b00t0x/WhateverXe/issues/239)

## 暂挂项与后续判定

- 用户正常重启后先确认 v9y UUID `183823A5-1939-3E33-95FE-1D1029118A11` 与 `xe-ccs-gather-fw-balance=1`，再对照首故障记录。当前运行态仍是 v9x，不能称 v9y 已生效。
- 下一次记录应区分原始提交停滞、CSB intake/退役、共享 reset 域寄存器恢复、当前与 pending bank 的实际重放。缺少哪一项就保留不确定性。
- 不伪造完成 stamp、不直接改队列游标、不强行释放 teardown 锁、不关闭 watchdog。当前没有足够证据为这些行为提供正确的资源生命周期保证。
- 本项保持未闭环；CCS 诊断缺陷修复、用户态异常分支修复均不等同于 RCS 初始挂起已根治。
