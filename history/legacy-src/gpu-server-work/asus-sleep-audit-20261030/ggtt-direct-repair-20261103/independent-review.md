# 独立审查：直接 LRCA 访问普通启动候选

此轮审查范围内，已修正的自定义缓存生命周期、上下文换代及 free hook 资格判断未发现剩余实现阻塞。结论限于进入普通启动资格验证；睡眠仍未修复。源码 SHA 见同目录 independent-review.json。

原生 free 入口前缀为 7 条完整指令、16 字节，不包含 RIP 相对操作或控制转移；完整原生镜像中未发现直接分支或符号进入其内部。实际 EFI 的 Lilu 为 1.7.3，UUID 为 38ACFA46-F60C-3795-B868-EF32F98C78ED，与编译依赖 1.7.2 不同。对实际二进制的 17 项检查确认，路由可搬移 5、6、16 字节三种完整前缀；范围均被上述原生前缀证明覆盖。证明脚本与结果位于 native-free-hook。间接计算目标未穷尽，实际安装仍须启动验证。

审查发现 Lilu 可先写入 original 指针、后因内存保护失败返回非零错误，而包装模式只把非零值当作成功。候选现已在安装前清空旧错误，并同时要求 routeAll 成功、getError 为 NoError 及 original 非空。freeHook 字段表示 API 接受安装；新 freeCalls 计数用于观察实际回调。参考实现可查 [Lilu 路由源码](https://raw.githubusercontent.com/acidanthera/Lilu/1.7.2/Lilu/Sources/kern_patcher.cpp)，实际版本结论来自本地 1.7.3 二进制。

缓存 retain 保护 CPU 对象存活。新增 owner key 防止旧上下文清空共享同一 buffer 的新缓存；单调 generation 使旧 lease 无法重新冒充当前上下文。所有生产 publish/take 操作与 copyIf 共用 image 事务锁，锁内先校验 generation，再读取 PTE 和 BAR 载荷。锁序统一为 image → cache；metadata 仅转移指针，可能析构对象的 release 全部位于两锁外。native free 清除当前缓存后恰好调用一次原始 free。正常 acquire 需在 cache 锁内执行非阻塞 retain，以防与最后引用释放竞争。

已读取的 ASan/UBSan 与 TSan 结果各有 16 个场景通过，包含各 2000 次修复/复制差分及 500 次 buffer 替换。本审查没有重复执行这些测试，也没有进行目标机或 EFI 操作。

仍需保留的边界：

- 事务锁只约束自定义访问与缓存换代；原生 PTE 写入、GPU 和显示取页不经过该锁。PTE 再读只能事后发现变化。
- MMIO 映射存在、buffer retain 与读回均不能证明 GPU 已上电，也不能阻止 BAR 映射撤销。
- 旧 lease 在早期校验后仍可做 CPU metadata/cache 准备；决定性的锁内校验保证其不再读取或写入 PTE/BAR 载荷。
- 本候选消除三个自定义 GGTT[0] 临时借用入口；其他既有写入者及 v71 保持原样。
- 实际 PM 暂停、排空、唤醒、teardown、原生提交门控与 timer 归属仍留待下一阶段。

普通启动需核验精确候选 UUID、启用参数、status v2 的初始化/profile/freeHook、errors 为零、上下文创建与 publish 记录；另行观察 freeCalls。用户确认桌面、亮度、声音和触摸后才完成此阶段。该结论不能用作完整睡眠通过或故障根因已证明的证据。
