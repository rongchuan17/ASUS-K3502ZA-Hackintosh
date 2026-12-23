# 合并候选独立审查

**可接受这份精确候选进行可回退的普通启动安装。** 未发现实现或包内容阻断；尚未实机完成新候选启动资格，亦未证明本机失败睡眠经过所修复的 power0/stop 路线。

审查绑定 UUID `6D1A0A03-FA78-3910-8A92-CA9BB00076B9`，binary SHA256 `61719e7f4341e2c6f7550f42e76e5f6fea03b5f4fee16308457606240065b145`，controller SHA256 `56ffedcd15389f69bfc1db775f08eb53b11243b559113083e0ad0daf8bafa57e`。

相对已实机的 C854，只有 kern_gen11.cpp 的四组已审 stop 插入和两个逐字节相同的 policy/runtime 新头文件；逆变换恢复原 cpp，其余47文件完全相同。FW 所有者、原 body、独立60秒排空及相关4文件完全保留，direct LRCA、核心 ForceWake、V71、原有修复没有改动。没有新增 native hook、等待或硬件 IO。

三份构建源码清单与当前50文件相同，UUID/SHA、strict codesign 和导入集合新鲜复核通过；273条告警与基线相同。合并后二进制 guard 仍从 8(%rbp) 捕获 frame0 caller，匹配精确 power0/service-stop 返回PC，只调用原 trampoline 一次，保留RDI和原RAX，AL仅用于遥测，直接越过全部旧 reset pre/post。其他调用以及 profile/route 未接纳情形保留 legacy。原stop候选的具体契约独立审查仍有效；合并后 policy、抽取guard/runtime和两个 native fixture 的散列均相同，ASan/UBSan 120差分、80 CALL→entry JMP、40 mode 尾JMP通过。

两文件 candidate/rollback 的散列与manifest一致，本地完整305文件备份一致；config只追加 direct、FW cutoff、stopcontract 三个参数，其他 plist 和风扇值不变。原Info/CodeResources与新binary的mixed strict签名复核通过。ocvalidate仍是版本不匹配下的同12项既有问题，不是全部通过。

controller 的 context/atomic/restore/main AST 与此前已审 C854 完全相同；新读取策略严格核验96字节 stop ABI、requested/validated/enabled和零error/reserved，以及marker，并把shutdown分支是否触发单独报告。11个策略回放通过。20:57的只读预检Boot为恢复启动 AC0E7354…，全部软件检查通过、before清单为原305基线。安装时仍需再次核验身份/基线，先保存并读回 `ASUS-SC1-d1a32e78813b` 救援副本，再仅替换NG/config并核验完整EFI；未知内容应拒绝覆盖。

安装后由用户普通手动重启。保持清醒直到真正读到 FW closed、无在途body、计数冻结；60秒本身不能代替证据。随后核验新UUID/原生图像/完整参数、六标记/除零保护/被动风扇、direct路径、SleepCount0、同boot、stop ABI与用户日常功能。shutdown计数即使为0也可认定普通启用资格，但必须明确该硬件分支未触发。启动资格通过后先回退磁盘，再单独准备任何手动睡眠；无自动电源动作。

这份已知 native shutdown 契约修复不能被表述为已经定位睡眠根因，profile和计数也不是GPU已空闲/电源就绪证明。审查细节和绑定散列见 `independent-review.json`。本次审查不写EFI，不执行电源操作。
