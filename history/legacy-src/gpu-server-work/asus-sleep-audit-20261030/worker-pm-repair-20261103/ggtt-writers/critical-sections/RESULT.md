# GGTT0 临时借用的可实施临界范围

审阅对象为本轮 `project/src/NootedGreen/kern_gen11.cpp` 的三个借用函数；`audit.py` 证明三个函数体仍与固定 B366 完全相同，并导出精确 B366 反汇编。仅写本目录分析产物，没有改主源码或访问实机设备。

## 结论

**三个原样函数不能整体包 IOSimpleLock；抽出日志后，savePTE 到最终 restore+flush 可缩成没有分配/映射/原生回调/显式等待的固定长度自定义 CPU 事务。** 这是可以立即实现和离线验证的同步范围，不必等故障现场才确定。但它只保证参加该锁的自定义 CPU 路径不互相踩 PTE0，尚不能保证原生 GTT writer、GPU命令、硬件下电与之互斥。

锁选择上，已移出日志、映射、`wbinvd`，且使用有界直接 BAR 访问之后，`IOSimpleLockLockDisableInterrupt` 可作为这段短 CPU 事务的候选。普通 IOLock 不能在尚未核对的原生持锁/IRQ上下文中直接使用；异步工作队列不能直接代替同步 repair，因为原函数返回后 native 可能立即提交该 context。不能只对每次 PTE 写加锁，也不能借用前停一下 v71 就认为有互斥。

## 逐条窗口核对（本轮源行号）

| 借用者 | 当前完整窗口 | 窗口内需搬出的操作 | 留在最小事务内的内容 |
|---|---|---|---|
| `xeLrcaRepair` | 7960–7982 | 7977 一处 SYSLOG，含 ap[1] readback；先保存 readback/是否复制到栈，恢复并解锁后再日志。 | save LO/HI；ctx映射+flush；96DW读栈；slot映射+flush；检查slot头，最多96DW写+sfence；恢复LO/HI+flush。 |
| `IGHardwareContextinitWithOptions` | 8973–9024 | 8979 IOLog、8983 SYSLOG、8990 SYSLOG、9018 SYSLOG，共4处；把ap[0..3]/ap[80]/头/分支/修复结果保存到栈，解锁后输出，不能把ap指针留给延后日志解引用。 | save；page1映射+flush；读头；无效时直接读RCS ringStart/ctl、固定80DW清零与13处LRI/marker写、sfence；恢复+flush。ring MMIO保留临界区可避免额外改变取样时点。 |
| `IGHardwareContextwithOptions` | 9092–9135 | 9103、9113、9123、9126、9130 SYSLOG，9117 IOLog，共6处；slot头、slot前8DW和分支结果先保存，最终恢复后输出。 | save；ctx映射+flush、96DW读栈；slot映射+flush；读slot头/必要诊断快照；条件96DW写+sfence；恢复+flush。 |

三个窗口内均没有 `IOMalloc/IOFree/new`、映射创建、`FunctionCast` 原生调用、IOSleep/IODelay 或 thread wait。栈数组 `uint32_t buf[96]` 是固定栈存储，不是动态分配；也可提前声明，使临界区更易审查。

窗口之前的操作须保持在锁外：

- 三处 `setApertureIfNecessary()`：7951、8964、9080。它可能调用 `iGPU->mapDeviceMemoryWithRegister(BAR2)`、对象虚方法及日志（`kern_green.cpp:338–348`），绝不能置于 spinlock 内。应在可睡眠初始化阶段预建一次 aperture，另外证明其存活，不在borrow锁内懒创建。
- `wbinvd`：7958、8963、9089。目前均在save之前。它是全缓存写回/失效，延时不可由固定字节数推断，不要搬进禁中断区来“加强原子性”。也不能把它当作互斥或GPU idle证明。
- `initWithOptions` 原生调用8945–8946、`withOptions` 原生调用9036–9037都在borrow之前。保留这个位置，避免withOptions原生内部调用initWithOptions时递归拿同一borrow锁。`xeLrcaRepair` 内没有原生回调；其调用者也在自己的原生调用之后才进入helper。

## 必须连同锁一起解决的调用隐藏行为

现有 `NGreen::readReg32/writeReg32`（`kern_green.hpp:82–130`）不是纯粹一条已验证BAR内访问：每次会调用 `rmmio->getLength()` 虚方法；越界时通过共享 PCI INDEX2/DATA2 间接窗口访问。B366 精确反汇编亦保留这些虚调用与 fallback 分支。它们不是此处已证明可阻塞的函数，但也不能未经说明当作“锁内完全无调用的直接MMIO”。

建议实现一个只供该事务使用的、限定寄存器集合的 direct-BAR view：

1. 在上层已持硬件/对象存活lease期间，于临界区外取得并验证map对象、BAR指针、缓存长度、aperture指针/长度和目标PTE索引范围；锁对象在可睡眠初始化阶段分配。不能只用mmioValid替代此lease。
2. 入锁后重新确认该view的generation仍有效，使用直接 `volatile` BAR访问；所需GGTT目标PTE、PTE0、flush寄存器及init分支的0x2038/0x2040均须在范围内。若不在范围内，在改PTE之前拒绝并记录结果，不能在该短锁中偷偷退回INDEX2/DATA2。
3. 把目标ctx/slot PTE快照也放在共同事务内，再保存PTE0。否则后续若有同锁保护的目标PTE写入者加入，旧快照会在锁外变陈旧。当前还需单独建立与原生writer的协议；新锁本身不会同步它们。
4. 维持完整 save→map→flush→aperture→restore→最终flush→unlock 顺序；所有错误出口在第一次改PTE之前，或通过单一恢复路径；不可从已借用窗口中直接return。
5. 解锁后只使用栈快照输出日志，不再读aperture。启动安全页安装与v71修正也必须参加同一事务锁；v71比较应同时覆盖LO/HI，而非只看LO。

移除日志后，xeLrca/withOptions各自最多96DW读+96DW写，init最多80DW清零+13DW修复写；不含固定循环外的无界操作。**这只给出指令数量上界，没有给出硬件访问耗时上界。** 在设备掉电或总线异常时MMIO仍可能出问题，不能靠spinlock替代上层硬件准入/排空。

## 机制选择与边界

本地精确 SDK 的 `IOLocks.h:367、409–436` 明确：IOSimpleLock禁抢占、不可跨阻塞操作、应短持有；LockDisableInterrupt先关闭本CPU中断，UnlockEnableInterrupt恢复原状态。因而所有参加路径统一使用保存/恢复中断状态的版本，可避免同CPU中断在借用中重新取得该锁。只给v71使用禁中断、其他路径用普通锁不构成统一规则。

入锁后不得再拿日志/分配/映射/驱动锁，不做wait、不回调native、不做PM acknowledge；PM关闭准入和wait必须在此锁外。任何native外层锁→borrow锁关系，仍须确保没有相反方向borrow锁→native锁；此重构通过移走调用可显著缩小锁序核查，而不能声称已证明全系统无环。

对强制repair不能在try-lock失败时悄悄跳过：这会改变上下文在首次提交前必须修复的约束。若选择让v71 try-lock失败时跳过一次tick，则必须明确borrower负责恢复已验证安全PTE；它并不保证borrow期间GPU VA0访问安全。CPU锁不约束GPU读取页表，也不约束未加入锁的原生GTT直接存储。这些问题仍是可安装候选的独立门槛。

另一个现存问题：`v508Count` 在4时封顶，而窗内日志检查`<=4`，所以标为“前4次”的详细ctx/slot日志实际不会停止。这不是本轮引入，也不证明睡眠根因；在搬日志时应把“本次是否属于前4次”保存成局部布尔，避免继续沿用封顶计数的判断。

可复核：`python3 audit.py`。输出为3个函数体与B366一致，borrow窗内日志点1/4/6，窗口内分配/映射/原生回调/显式等待token为0；这里只是词法清单加手工语义审阅，不是调用图或硬件时序证明。
