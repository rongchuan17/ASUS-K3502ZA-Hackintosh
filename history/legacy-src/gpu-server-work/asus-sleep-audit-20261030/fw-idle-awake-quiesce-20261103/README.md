# ASUS：清醒时排空 ForceWake idle watchdog

本候选用于推进睡眠修复中的一项可验证排除：**在仍然清醒时先证明可选的 FW idle watchdog 已完整退出、不会再运行，再安排后续睡眠对照。** 这样失败后即使没有新日志，睡眠前已保存的证据仍能排除“该 watchdog 在睡眠转换中继续访问寄存器”。这不等于排除核心 ForceWake、已有硬件引用或所有其他后台任务，也不等于睡眠已修复。

## 当前基线

**本候选已完成一次手动睡眠，仍自动重启，用户报告已经恢复。现内存和UMaster均为原B366，全305文件和原修复核验通过。** 当前恢复 Boot `AC0E7354-A37C-4207-833A-0B95608CCF1E`。本轮已结束，不再使用下文旧的启动/睡眠步骤安排新试验。

失败前C854普通启动资格通过：watchdog在Sleep Count=0时已完整退出，493 dispatch/completed/rearm两样冻结，errors/inBody=0。详见相邻 `manual-sleep-fwquiet-20261103/本轮结论.md`。这排除该optional watchdog持续执行是本次复位必要条件，不排除核心ForceWake、已有引用或其他GPU路径。

上一普通启动加载 direct LRCA 候选 `0861AD04-8755-3246-A14F-6EC3308F14CF`，Boot `206D478F-152E-43C5-947C-EEC1195C29FD`。用户确认桌面、视频、亮度、声音、触摸全部正常。其直接复制3、native free25、错误0；条件源修复没有触发，实机写入资格仍未认定。UMaster磁盘两原文件已恢复，全部305文件回到B366基线。

本候选以这份已经启动使用的direct源码为基础；不会把本轮其他未实机的V71门、ACK协议修改、native PM hooks或stop contract修复混入。

## 具体改动

- `-ngreenasusfwquietqual` 启用单独的原 FW idle watchdog 调度所有者。保留首次5000ms、以后100ms周期；改成单一ONCE call并保留IOService引用。
- 原 `xeFwIdleWorker`、核心 `forceWake`、ACK/fallback、native引用计数和属性发布的函数体逐字节保留。旧raw句柄保持null，因此原body最后的raw rearm不会发生；续挂只由新所有者负责。
- 在watchdog启动后60000ms安排独立的ONCE资格回调。它先关闭续挂，再 `thread_call_cancel_wait` 等待完整退出；只有Paused、无body、dispatch==completed才发布closed状态。
- 资格回调在独立kernel thread-call中运行，只持新增owner锁，避免将这次等待塞入持有未知原生锁的PM回调。原body不会反向获取该锁。
- watchdog关闭后保持暂停直到下次启动。核心ForceWake、V71/GGTT保护、同步LRCA、AUX、光标、BCS、UI、D13、NVRAM和时序除零保护保留。关闭可选泄漏回收器可能使后续未平衡引用不再被周期回收，因此这是临时对照，不是最终电源实现。
- 无新增native entry hook，无PM回调修改，无睡眠、熄屏、重启、风扇或系统驱动文件操作。资格timer/句柄及服务引用有意保留到本次启动结束；未实现一般卸载/teardown方案。

## 已完成验证

| 项目 | 结果 |
| --- | --- |
| 完整构建与签名 | UUID `C854843C-6D6C-3D77-882A-C096F2F04902`，SHA256 `65d0dde7ea4aba45bde831d9e57e777987bf8f570414942677d5d51734207fea`；编译前后源码hash一致 |
| 源码保留 | 撤去3组精确插入后原cpp完全一致；其余43个原文件hash相同，新增4文件与编译树一致 |
| 编译告警 | 273，与原基线相同 |
| 新导入 | 8个；全部在已保存的同Kernel UUID导出表中找到，见 `source-verification.json` |
| ASan/UBSan、TSan | 各6场景：pending取消、body排空、kernel epilogue等待、实际ONCE回调、重复关闭、分配失败与拒绝重试 |
| 资格读取策略 | 7个回放场景；拒绝首样本仍Closing、计数变化、提前睡眠、error、短ABI、错误UUID；未触发的direct源修复单独记录 |
| 两文件事务 | context/atomic/restore/main与上一已审控制器AST相同，可复用9组故障检查；独立审查在 `review.json/md` |
| config与签名 | 仅追加已验证的direct参数和本轮FW参数；其他plist语义、风扇配置保持；原Info/CodeResources与新binary混合strict签名通过 |
| ocvalidate | 1.0.7版本不匹配；原/候选同12项既有问题，仅路径和运行耗时不同；没有“全部通过”结论 |

主机测试没有执行内核或硬件，不能代替接下来的普通启动资格。新参数的60秒只是排程时间，不能单靠“已经等了一分钟”判断排空完成。

## 安装、资格与回退

案例 `f34df6a5-6ec8-48d0-aff0-c655daf0c184`。写入范围为：

1. `EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen`
2. `EFI/OC/config.plist`

`control.py install --apply`先核对UMaster分区UUID及USB祖先、全部305文件、当前direct运行启动，再在U盘根目录 `ASUS-FQ1-f34df6a56ec8/` 保存并读回两份原文件，最后原子替换并全EFI复核。失败时按已知内容回退。安装事实以receipt为准，离线包存在不代表已安装。

普通手动重启后先保持清醒，确认日常功能。`control.py qualify`要求：

- 新候选UUID、完整参数、原生图像、六修复、除零保护、风扇状态匹配；direct非条件路径和free回调实际出现，错误0。
- `debug.ngreen_asus_fw_awake` 为version1、80字节；两次采样均phase3/errors0/timerPhase1/inBody0。
- watchdog实际dispatch>0，且dispatch==completed；两次采样的dispatch/completed/rearm计数冻结。
- cutoff完成时间至少晚于启动60秒，本启动 `pmset -g stats` 的Sleep Count仍0，采集首尾Boot UUID一致。
- 用户确认桌面、视频、亮度、声音和触摸正常。

资格通过后先恢复磁盘原两文件、全305文件回基线，让本次候选只在当前内存保留。然后才能形成单独的手动睡眠对照；本包不会自动安排或执行该测试，睡眠仍可能复现此前的自动重启。

终端回退：本目录执行 `python3 control.py restore --apply`。如果无法进桌面，可从同一UMaster的 `ASUS-FQ1-f34df6a56ec8/OC/` 对应位置复制原config和NG binary回EFI；不固定UEFI fs编号。原两文件本地副本在 `review-package/rollback/`。磁盘恢复后，下一次普通启动才切回内存中的B366。

后续解释边界：成功只能证明该组合在一次实机睡眠中可用；失败只能在已保存闭门证据的条件下排除该 watchdog 的后续活动，不能排除核心ForceWake或所有GPU路径。
