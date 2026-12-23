**2026-11-03 修复工程进展：已完成实际源码改造和完整构建，整机睡眠尚未修好。**

本目录是隔离开发与审阅产物，当前 kext 不具备安装资格。真实 PM 准入/恢复及 teardown 尚未接入；不能因完整链接或测试通过就安装。当前机器仍保留正常 B366，未修改 EFI、系统驱动或电源设置，没有新增睡眠、熄屏、重启或风扇动作。

**本轮实际完成的代码**

- 在 B366 隔离副本中，将 v71、forcewake idle、fbTimings 三类任务接到永久保存的 ONCE call 所有者。保留原周期：v71/FBT 50 ms，FW idle 首次 5000 ms、随后 100 ms；FBT 成功或第 6000 次结束后不再续挂。任务句柄、IOService retain 和取消等待有明确接口；最终驱动终止调用仍待绑定。
- 增加 `beginPause / finishPause`，允许先关闭全部适用任务的续挂准入，再在已核对的可等待上下文逐项排空；增加软件状态快照。接口本身不证明设备有电，也不向系统确认 PM 完成。
- 修正“最后一轮 body 与关闭并发”时丢失 Ended 状态的竞争，防止本应完成的启动任务被恢复到可运行状态。另区分 v71 因暂停而跳过本轮和因真实终止条件而结束，避免误判为永久完成。
- 修正新的只读采集器对 `ioreg` 无匹配空输出的处理；仅在返回码 0 且 stdout 严格为空时接受无节点，非空损坏 XML 仍报错。旧案例原始采集器及证据没有覆盖。

实际源代码差异为 `kern_gen11.cpp` 和两个新增头文件；其他 B366 源文件逐个哈希相同。V116/GGTT 安全页、PTE 与 TLB flush 原保护块保持逐字相同；BCS、UI、D13、光标、AUX 亮度、NVRAM 绕过及除零保护没有被撤掉。

**验证结果**

| 项目 | 结果与边界 |
| --- | --- |
| 完整基线/审阅版构建 | 均编译、链接并通过本地签名验证；审阅 UUID `3B211358-4E6D-3DC8-9290-9D96BC790E46`，SHA256 `ccd12fadb4eff19239c79a08996e267e495bfbf0878b314592470aa65b0d8146` |
| 基线复现 | 部署 B366 的全部代码、cstring 和数据节与本轮基线构建相同；只读常量仅有构建日期 `2026-10-31`→`2026-11-02` 的三字节差异，未宣称整个二进制相同 |
| 编译告警 | 完整基线/初始成功审阅构建均 273 条，未新增告警消息；kern_gen11 单元已有 147 条 |
| ASan/UBSan、TSan | 各 13 组场景及 300 轮暂停/恢复通过；硬件访问均是用户内存替身，不是 GPU 睡眠验证 |
| 内核适配 | 含两阶段关闭、Ended、快照和 shutdown 的对象编译通过，12 个依赖与此前同 UUID 内核精确导出核对清单一致；该对象未执行 |
| 当前 B366 任务清单 | 18 个 allocate、22 个 enter、0 个 cancel/free，15 个回调；源级排程点全部归属，不表示原生间接硬件调用全部证明 |
| 原生 PM 边界 | 46 项精确指令检查、6 个真实 KC format11 虚表链成员通过；不等于故障时路径执行证明 |
| AUX | 26 项精确图像核查、70 个宿主策略案例通过；尚无合格的实机供电适配 |
| 原生 GGTT 写入 | 18 项精确指令检查；已区分 FB manager64 与 accelerator 直接映射写入两类，未宣称覆盖全部写入者 |

可复核入口：`verify_build.py`、`inventory/inventory.py --check`、`pm-binding/audit.py`、`aux/audit_aux.py`、`ggtt-writers/audit_native.py`。构建脚本和日志保留在本目录；`candidate-build` 只表示开发构建，不是可安装包。

**本次实时基线**

`readonly-20261103-021423/snapshot.json` 核对启动 `42828812-FD7D-4166-9CBA-CA692680DBA1`。用户确认 01:29 是普通手动重启，桌面、亮度、声音和触摸正常。B366、原生图像、六标记、除零保护、风扇被动状态和 UMaster 的 305 个常规文件均通过；采集前后同一启动。当前不需要回退或重复恢复重启。

**真实 PM 接入已收窄到具体问题**

1. 外层 `IOGraphicsAccelerator2::system_will_sleep` 入口早于它自己取得 accelerator+88；内层 TGL `systemWillSleep` 已持该锁。外层入口还没有被证明不持其他相关锁，不能直接据此阻塞等待。`stopGraphicsEngine` 明确要求调用者已持 accelerator+88，不能把它当作无锁排空点。
2. WillSleep 中两个所谓 lock/unlock 虚槽实际只是 ktrace；原生基类调用是 unwire 内存，不是停止 engine 的证明。该链没有给出自定义任务排空或 GPU idle 的保证。
3. 原生 `startGraphicsEngine` 返回前已 enableAccelerator 并提交三次 stamp 命令。现有 submitExecList 路由覆盖了已核对的 scheduler5 stamp/reset 路径，但不能证明运行中的旧命令和显示取数已经受保护。简单“原生 start 返回后再恢复 GGTT”明确太晚。
4. GGTT 不只有一个写入者。FB `restoreGTT` 从索引 0 通过 RegisterAccessManager 写回保存表；Graphics 的 global-page-table init/map/unmap 则直接写映射，绕过 FB manager。NG 自己也会临时借用 GGTT[0] 映射其他页再恢复。仅在提交入口再写一遍安全页，或只 hook FB manager，都不能自动组成正确的所有权协议。
5. 当前 ASUS AUX 亮度是同步调用；legacy 异步 AUX 和 retry 被当前配置门槛关闭。`hwRegsNeedUpdate → adlpDcExit` 仍是需要统一准入的同步硬件旁路；只取消 timer 不能封住它。

因此没有把暂停操作挂到一个已知可能错误的入口，也没有制作供用户试睡的安装器。剩余工作不是笼统的“等现场”，而是 **GPU 提交/显示取数与 GGTT 写入者的共同所有权、原生降电前排空，以及同轮次恢复准入**。

**AUX 的新结论和实施边界**

两个原生调用者不仅比较 Timeout，还把返回 0 当作“本层需要最后 disableVDD”的标记。Unsupported、NotReady 等非零非 Timeout 值仍继续 DDC/DPCD，并跳过释放；原生此处使用的 Aborted 表示无需本次获取。常量成功、常量 Unsupported 或单纯改返回类型都不能补齐供电契约。

原生 C40 manager 只保存映射裸地址；stop 会释放 C70 映射，但没有直接清空 C40/9B0。因此指针非空也不能证明调用安全。下一适配必须在原生释放映射之前关准入/排空，且新获取失败要在同一所有权下清理。详见 `aux/RESULT.md`，没有直接恢复危险原函数。

下一实现顺序：先根据 `ggtt-writers` 明确所有当前可达临时映射与原生写入者的保护/锁关系，完成共同 GGTT 所有权；再决定能否在真实 PM 边界安全关闭 v71，并接通同步显示/AUX 旁路和终止路径。条件未成立前，现有审阅构建保持未安装，不能安排一次睡眠来代替这些接口工作。
