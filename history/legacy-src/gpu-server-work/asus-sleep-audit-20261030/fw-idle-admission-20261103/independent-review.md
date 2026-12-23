# FW idle admission 原型独立审查

在当前文档约束下未发现剩余实现阻塞。它仍是尚未绑定原生PM的原型，不能作为硬件已断电、GPU idle或可立即试睡的依据。

初稿中可转移lease与按获取线程计数不一致，可能漏判自等待；主代理已改为禁止copy/move，使用C++17返回值消除，并在bool/cancelled中核对当前线程。

所有会取得IOLock的入口及lease析构必须运行于可睡眠线程且不持原生自旋锁。只有cancelled走原子读取，可在ACK轮询持自旋锁时使用。初始化必须在并发发布前完成，所有lease都保持在获取线程，owner/runtime/lock必须永久存活。

闭门、活动计数、排空和同epoch重开顺序一致；排空拒绝自身lease和过时代号。发生代号上溢后保持terminal，不允许重新开放。永久锁避免状态查询与销毁并发。

ACK协议在fallback请求发出后，即使观察到取消，也会成对发出clear；外层lease须保持到clear发出以后。这里只证明clear命令已发出，未证明设备确认或posted MMIO write已完成。实际PM接入时须补足映射/边界、posting read或ACK契约、硬件引用及调用者锁关系。

建议性改进：beginClose推进epoch时可通知旧ticket waiter尽早拒绝；当前等待到active归零再被通知也不会误判排空成功。

最终文件hash与范围见 independent-review.json。审查没有运行目标机代码、修改EFI或执行电源动作。
