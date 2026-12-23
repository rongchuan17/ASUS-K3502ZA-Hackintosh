# FW 排空失败后的剩余异步任务与 V71 边界

本轮未查询实机设备、未修改 EFI、未安排电源动作。审查基于本地固定源码和 UUID 匹配的原生图像。用户报告的这次自动重启仍由独立案例 `manual-sleep-fwquiet-20261103` 记录，不能据此认定核心 ForceWake 或所有 GPU 后台路径已被排除。

## 下一工程选择

**保留 V71/GGTT0 保护，先消除其构建阻碍；不把“暂停 V71”直接做成现场试睡候选。** 构建修复已在 `../v71-pm-gate-20261103` 完成，见 `privatefix-verification.json`。编译失败源于自由 helper 访问 NGreen 私有成员；改由现有 friend `Gen11::start` 在锁外取得 BAR 指针和长度，再传给自由 adapter。未改变原始 V116 低位比较、条件 LO→HI→TLB flush 和原定时器尾段。

新隔离构建 UUID `B336D6F1-5261-355A-8822-77DCD7474428`，SHA256 `2a008da6442963009603defa3b3e71b534e1fcbc6532c61ea32f72a67b56ea1f`。46 个源码文件编译前、编译后、签名后清单完全相同；strict 签名通过。告警 273，与 direct 基线相同；导入集合完全相同，无新增或删除。ASan/UBSan、TSan 各 7 场景、3000 个 legacy 差分、200 轮并发关开通过。原失败构建和修改前源码留存。以上是主机/构建证据，不是内核或硬件行为证明。

## V71 为什么仍不能清醒后永久关闭

当前 V71 每 50 ms 读取三个诊断寄存器，并在 GGTT0 低位不等于安全页时重写 LO/HI 和 flush。payload 后才检查 `mmioValid()`，该检查只表示映射存在；它不会证明寄存器仍可访问。关闭硬件 gate 确实能排空这个有限 CPU 段，却也会停止安全页保护。

direct LRCA 已移除三个当前可达的自定义 GGTT0 临时借用，但没有改变精确原生的 FB `restoreGTT` 从 index0 写回，以及 GFX global PT init/map/unmap 的直接存储。后者绕过 FB manager hook。不能由“自定义借用已消除”推导“安全页不会再被覆盖”，也不能只在提交后补写；旧 GPU 命令和显示取数不受一个新 CPU 锁约束。

已有 V71 gate 提供 epoch、有限 IRQ 锁内直接 BAR payload、闭门后旧 ticket 拒绝。它没有提供 GPU idle、原生 writer 所有权或真实 PM 就绪证明，因此仍 `installable=false`、无 PM 绑定。

## 更晚的 outer WillSleep 返回点仍不是屏障

本轮 `audit.py` 针对 TGL UUID `BA3AA1C0-FE6B-33B3-9D85-73F848394E3D` 和 IOAccel UUID `6C4A16B1-66DC-3A8B-9F0B-D3E027B16EB1` 保存精确字节、指向和函数反汇编。

- outer `system_will_sleep(true)` 在 accelerator+0x88 下调用 TGL `systemWillSleep`，随后设 sleeping bit0，并在返回前释放 +0x88。
- scheduler5 的 WillSleep 跳到基类；基类锁住自身+0x440、取消原生 timer、disable event source、清+0x450。它没有直接调用独立存在的 `waitForGpuIdle`。
- bridge WillSleep 调 `finishAllStamps(0x2b)` 后直接尾跳 `disable`，不检查返回值。disable 又调用 finishAllStamps、禁中断和 event source；scheduler5 的 slot1a8 精确指向 `disableInterrupts`。这些操作不等于停止引擎。
- Fast finishAllStamps 遍历 finishStamp，并保留 -1 失败语义；finishStamp 有间接 wait/finish 入口和 channel restart/retry 分支。**本报告没有说它“不等待”。** 即便某次 stamp 处理成功，也不能据此覆盖显示取数、所有 writer、所有既存命令的硬件 idle。
- 已核对的 `IGAccelFIFOChannel::submitStampCommand` 局部测试的是 enabled bit1，而不是 sleeping bit0。scheduler5 push 本体排队后 notify，没有直接取得 accelerator+0x88 或检查其 sleeping 位。上层可能提供序列化，但“所有入口都遵守该位/该锁”尚未完成闭包，不能据局部代码假定成立。

因此，原 native outer WillSleep 返回后再关闭 V71，比在通知前关闭更晚，但仍没有足以承诺 GGTT0 安全的消费者屏障。power0 和服务 stop 入口更早 close 可以减少掉电中的 CPU MMIO，却不能补足通知路径的安全页保护。没有接入这类未经证明的 PM 绑定。

恢复端也不能等 outer DidWake 或 setPowerState 返回后才恢复所有同步保护：原生 start 返回前已经提交首批 stamp。必须保留现有同步 direct LRCA/GGTT 路径；setPowerState 返回 0 或写 ordinal=2 不证明 start 成功。

## 其他定时任务可如何推进

| 任务 | 已知情况 | 最小后续工程 |
| --- | --- | --- |
| optional FW idle | 当前案例已清醒完整排空仍失败；只排除其持续执行是该次复位的必要条件 | 不重复同一对照；继续保留核心 ForceWake |
| fbTimings | 成功时设置 gFbtDone 后直接 return；未成功最多 6000 次，自身有 singleton saved handle | 可沿已有 ONCE owner 保持 Ended 并在清醒资格回调 cancel_wait；必须观察完成/排空，不能按桌面正常猜测 |
| boot diag 10s/40s | 一次任务，但涉及 MMIO，原句柄不提供统一终止证书 | 增加入口/出口完成证据或纳入保存句柄的 owner；启动年龄不是退出证书 |
| IRQ watchdog | 原静态最多 5 次，仍读写寄存器；链式分配丢失旧 handle | 改成固定 owner 并保留原次数/周期，清醒时完整 cancel_wait，不以过去 10 秒替代证据 |
| boot hold timeout | 回调可写显示寄存器；gXeBhDone 在 release 写入之前设置 | 不能仅观察 Done=1 判退出；需完整 body 完成证据/排空，先证明不再承担有效启动保护 |
| cs-state/publish | 主要是对象/日志/属性，无已识别直接 MMIO，存在 native 间接和生存期 | 不混作持续 MMIO 根因；随最终 teardown 处理持有引用和回调退出 |
| V60/V45/retry/legacy AUX/xpApply | 当前参数门槛关闭 | 保持关闭，不为排查开启；同步 ASUS AUX 另行处理 |

## 部署门槛

可以继续做纯策略模型：设备 identity、sleep epoch、迟到 native return、重复 close、power0/stop 叠加、取消睡眠、wake 和 start 成功事实的组合；该模型不能生成缺失的硬件屏障。真正允许暂停 V71 的候选仍须给出：睡眠窗口内 GGTT0 writer/consumer 的共同保护、首次 native 提交之前的有效安全映射、同 epoch 的重开权，以及终止后映射不再被访问。没有满足这些条件前，应推进已有 stop wrapper 的精确原生 power0/stop 契约修正或 AUX ABI 修正等独立确定缺陷，并保留原 GGTT0 保护。
