# ASUS：原生关电 stop 契约修正，保留 FW 清醒排空

**本候选已完成一次手动睡眠，用户报告21:09自动重启并中断后续启动。现已恢复原B366，全部305文件与原修复核验通过。** 当前Boot `C9EE3CFF-9E4B-4D9C-A97C-584D6E8E74F6`。本轮结束，不继续沿用下文旧操作步骤安排睡眠或重启。

详细结果见相邻 `manual-sleep-stopcontract-20261103/本轮结论.md`。失败前FW358次完整退出、stop分类启用但shutdown分支0；复位后计数丢失，所以只能认定组合失败，不能区分关电分支未参与或修正不足。日志中21:09至00:59的间隔含用户中断，不能当作睡眠时长。

这是新的普通启动资格候选。上一 C854 组合已完成一次手动睡眠，仍自动重启，已恢复 B366。本候选不能沿用上一轮睡眠许可，暂不安排睡眠。

## 修正行为

精确 TGL 原生图像 `BA3AA1C0-FE6B-33B3-9D85-73F848394E3D` 中，`stopGraphicsEngine` 也被 power0 和 IOService stop 调用。原 wrapper 把所有调用当作 reset，在 native stop 后恢复 `RCS_CTL|1`，并执行其他 reset 专用寄存器操作。

本候选在现有 wrapper 入口保存真实 caller PC，仅对经过 UUID、Mach-O 布局、原入口字节、原生 callsite 与路由成功核验的两个原因短路：

| 原生原因 | 返回 PC | 行为 |
| --- | --- | --- |
| setPowerState(0) | TGL base+0x2aa6f | native stop 一次，原机器返回值不变，跳过所有 reset 专用 pre/post |
| IOService stop | TGL base+0x26463 | 同上 |
| 其他，包括显示模式变化 | 不匹配 | 保留完整原 wrapper |

没有新增 native 入口 hook、等待、MMIO 写入或 PM 成功返回。profile 拒绝或路由未被接受时保留原路径。当前尚未证明失败睡眠必经这两个 PC；修正具体契约问题不等于定位了睡眠根因。

本构建以已普通启动测试的 C854 为基底，仅叠加四组 stop 插入和两个头文件。C854 的其余47文件完全相同，包含原 FW idle body、60秒清醒排空所有者、直接 LRCA、V71/GGTT保护和原六项修复。没有混入 V71 gate、AUX 返回策略、通用 PM 草稿或 stop-only 旧构建。

## 构建与验证

- UUID：`6D1A0A03-FA78-3910-8A92-CA9BB00076B9`。
- SHA256：`61719e7f4341e2c6f7550f42e76e5f6fea03b5f4fee16308457606240065b145`。
- 完整50文件构建，编译前/后/签名后源码清单一致；273条既有告警，无新增；导入集合与C854相同，strict签名通过。
- 源码逆变换恢复C854逐字节一致；最终汇编核验 frame0 caller、精确两个PC、一次 native call、跳过原 body、RAX原值转发。
- ASan/UBSan 两精确fixture：120个guard差分、80个CALL→entry JMP、40个mode tail JMP；只执行stub，不执行Apple硬件函数。
- readonly资格回放11例，包含FW未排空/计数变化、错误驱动、stop未启用/错误/短ABI；zero shutdown counts单独记为未触发，不伪造成实机分支通过。
- context/atomic/restore/main 与已审C854控制器 AST完全一致。完整305基线、精确两文件包、混合原Info/CodeResources strict签名、仅追加3个参数的plist语义比较通过。
- ocvalidate1.0.7与实际OpenCore不匹配；原/候选同12项既有问题，没有全通过结论。

主机测试和静态审查不证明内核/硬件时序或睡眠修复。独立审查见 `independent-review.json/md`。

## 安装与资格

案例 `d1a32e78-813b-4b1c-abba-cbfad6a8c230`。物理范围仅 `EFI/OC/config.plist` 和 `EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen`。

`control.py preflight` 验证用户已恢复的 Boot `AC0E7354-A37C-4207-833A-0B95608CCF1E`、B366、原参数/图像/六修复/guard/风扇，以及UMaster分区UUID+USB祖先和全部305原文件。安装先创建并读回 `/Volumes/OC/ASUS-SC1-d1a32e78813b/` 的两份原文件，再原子替换NG→config，最后全EFI读回；已知中途失败按原文件回退。

普通手动重启后保持清醒约一分钟，先核验新UUID、全部原修复和日常功能、FW phase3/493计数以实际读取为准、不在途且冻结、Sleep Count=0；新增 `debug.ngreen_asus_stop_contract` 必须version1/96字节，requested=validated=enabled=1、error/reserved=0。shutdown计数0只能说明已启用，不能假称实际执行关电修正。

这阶段不执行自动睡眠、熄屏、重启、关机、风扇控制或系统驱动写入。资格通过后先 `control.py restore --apply` 恢复磁盘全部305文件，候选只留本次内存，再依据真实结果另定手动睡眠案例。

若需回退，本目录 `python3 control.py restore --apply`；无法进桌面时，将救援目录 `OC/` 下两文件复制回同一UMaster的 `EFI/OC/` 对应位置。不要固定UEFI fs编号或使用无时序除零保护的旧包。磁盘恢复不改变已经加载的驱动，下一次启动才回B366。

当前安装事实以 `installed-status.json`、安装/恢复receipt为准；本README和离线包本身不证明已写入机器。
