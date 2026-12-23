# ASUS GGTT 直接上下文修复候选

本轮目标是为睡眠电源边界修复移除一个明确的并发隐患：原来的三处 LRCA 修复临时把 GGTT[0] 改成源/目标物理页，再通过 BAR2 的地址0读写。这种临时改表不能靠“每次写PTE时加锁”覆盖其他CPU、原生驱动或GPU消费者。

本候选让源上下文走原生 IGSharedMappedBuffer 的长期 CPU 映射，目标走 BAR2+0x19000；三条 opt-in 路径不再改写 GGTT[0]。这是一项具体修复前置工作，尚未证明原始睡眠复位根因，也没有新的完整睡眠成功记录。

## 当前现场

- 用户报告本次为手动重启。只读快照：`../worker-pm-repair-20261103/readonly-20261103-180902/snapshot.json`。
- Boot UUID：`B9E80D0D-ED58-4654-8816-72035D6EB12B`；内存仍为原 B366。
- 内核、原生图形栈、六项修复、时序除零保护、风扇被动状态、UMaster 305文件基线全部通过软件核验。
- 本次重启的日常功能仍以用户后续实际观察为准；采集器不代替用户确认桌面/声音/亮度/触摸。

## 候选实现

1. 保留 B366 的 V509 修复内容和96 DWORD条件复制规则，以原生CPU映射+0x1000作为源。精确驱动UUID、getter机器码、CPU映射长度、目标整页边界全部检查。
2. 保留原生上下文持有的buffer额外引用；hook精确版本的 `IGHardwareContext::free`，在原生释放前退出缓存。reset路径通过buffer lease读取，避免解引用旧 `lastRCSCtx`。
3. 缓存以不复用代号区分上下文发布。发布、退役和内容复制共用事务门；旧lease即使对象仍活着，也不能继续读写BAR payload/PTE。原生retain/release及可能析构均在两个锁外。
4. 对本候选自定义的内容修复/复制串行化，锁内不分配、不映射、不记录日志、不调用原生函数。映射准备仍可能发生于旧cohort退役后，最终事务校验在PTE/BAR访问之前。
5. 精确原生加速器所有权转移模式（caps位5/6）暂不支持，命中时报告错误；当前已保存的启动证据这两位为0。
6. 增加只读 `debug.ngreen_asus_direct_lrca`，v2、64字节。`freeHook=1`仅代表路由API接受；`freeCalls>0`才能证明真实回调执行。

仅增加参数 `-ngreenasusdirectlrca` 启用候选。原定时器行为、V116 GGTT worker、BCS、UI、D13、AUX亮度、光标、NVRAM及除零保护原文保留。上一工程目录中的定时器所有权改造没有混入本候选。

## 验证和边界

| 已完成 | 证据 |
| --- | --- |
| ASan/UBSan与TSan各16场景通过；原规则2000修复+2000复制差分；500次缓存切换；旧代号、释放及并发复制 | `asan-result.json`, `tsan-result.json`, `test-direct.cpp` |
| 归一化原cpp/hpp逐字节一致，其余38原文件hash一致，4新增文件与编译树一致 | `preservation-verification.json` |
| 完整编译，源码编译前/后/签名后hash一致；273警告与原基线相同，无新增警告；无新增未定义符号 | `candidate-build/result.json`, `import-difference.json` |
| 精确原生free前缀与生命周期检查；实际EFI Lilu1.7.3路由17项检查 | `native-free-hook/verification.json`, `native-free-hook/router-verification.json` |
| 独立生命周期、锁、路由审查 | `independent-review.json`, `independent-review.md` |
| 只替换binary时原Info/CodeResources仍可通过strict codesign | `candidate-manifest.json` |
| config语义只追加一个启动参数，风扇和其他原值保留 | `prepare_package.py`, `candidate-manifest.json` |
| ocvalidate1.0.7结果与原config相同 | `config-validator-comparison.json`，版本不匹配且仍有原有问题，不能称全通过 |

主机测试不是内核或硬件验证。原生PTE写入者、GPU消费者、硬件电源引用和PM睡眠/唤醒/退出尚未纳入本事务门。PTE复制前后比对只能发现变化，不能阻止已经发生的原生竞争。当前普通启动候选保留这一既有目标slot兼容路径；完整睡眠验证尚未就绪。

## 普通启动推进和回退

已安装到物理UMaster，安装后全EFI复核通过；当前内存仍为B366，等待用户下一次普通手动重启。安装记录：`install-20261103-181705/receipt.json`；状态：`installed-status.json`。

候选UUID `0861AD04-8755-3246-A14F-6EC3308F14CF`，binary SHA256 `a8ee9c8f9ebe2c2ac01e44f77dbd269d9a27ae997c40be4c2d174e347e9cb193`。

安装范围只有 `EFI/OC/config.plist` 和 `EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen`。控制器先校验分区UUID和UMaster USB祖先、当前启动、全部305文件，再写两份原文件到U盘根目录救援树并读回，最后原子替换binary、config并全EFI复核。失败时按已知内容回退。系统驱动文件不在写入范围。

执行与结果以 `control.py` 和对应 receipt 为准；离线包存在不等于已经安装。控制器没有睡眠、重启、关机动作。

安装成功后由用户做一次普通手动重启，再运行 `control.py qualify`。需要匹配候选UUID、新参数、原修复、零错误、实际复制/修复计数及free回调，并由用户确认桌面、视频、亮度、声音、触摸。若有字段未执行，应保持“该路径尚未验证”。普通启动通过后先恢复磁盘两份B366原文件，让候选只保留在当前内存至下次启动，再开展后续工程；不会凭此直接要求睡眠。

终端回退：在此目录执行 `python3 control.py restore --apply`。它只接受原/候选两种已知内容，恢复后验证全部305文件回到基线。随后普通手动重启才会切换内存驱动。

如果启动无法进入桌面，使用其他系统或UEFI Shell定位同一UMaster分区（不固定fs编号），从U盘根目录 `ASUS-DL1-f657026d68ad/OC/` 的对应位置复制回原config和NootedGreen binary。两文件的本机副本还在 `review-package/rollback/`。需要恢复时应优先使用已有原文件，避免连续反复启动候选。

下一工程阶段：在三处改表借用退出并取得启动证据之后，继续把自定义worker/硬件访问接到精确的原生PM、唤醒及退出边界；那时再形成单独可验证的睡眠案例。

## 本次普通启动结果

用户已重启并确认桌面、视频、亮度、声音和触摸全部正常。Boot `206D478F-152E-43C5-947C-EEC1195C29FD` 加载候选，原修复/风扇状态通过。直接复制3、reset入口12、发布24、free回调25、错误0。条件源修复为0，原严格资格结果保持未通过；此条件分支尚无实机写入证据，不能为使计数增加而人为损坏上下文。已确认普通启动运行可用及上述实际路径。

磁盘原两文件已按计划恢复，305文件全回基线，当前内存候选继续存在至下次启动。本轮不要求再次重启或睡眠。结果：`qualify-20261103-182119/reviewed-conclusion.json`；回退：`restore-20261103-182217/receipt.json`。继续PM与自定义硬件访问边界工程。
