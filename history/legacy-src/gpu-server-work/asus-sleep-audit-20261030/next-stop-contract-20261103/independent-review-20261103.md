# 独立审查：native stop 调用契约

审查对象为 UUID `80C95471-FEAC-3CCD-8FAA-782B89FC7164`、SHA256 `f0b59874d7e42494ac93bf8ac4eeac3c5b8a198b2536e1173b7bdffd711beadd` 的精确构建。**未发现阻止普通启动资格准备的实现缺陷。** 本目录尚无完整部署 config/两文件事务包，不能据此称为已可安装的睡眠测试包。

精确 native profile 将 power0 的 CALL 返回点限定为 base+2aa6f，将 service-stop 限定为 base+26463。其他调用，包括 displayModeWillChange 的尾跳，保留原 wrapper。实际编译入口从 8(%rbp) 取得 frame0 返回PC；实际 Lilu 1.7.3 的 E9/FF25 入口改写为 JMP，不额外 CALL 或 push，因此保留原 native CALL 的返回地址。两个 fixture 的真实 CALL 字节及 mode 尾 JMP 已用 mock body 重跑。

被接纳分支位于整个旧 wrapper 之前，避免了全部自定义 reset pre/post，包括 PSMI/BCS/GDRST、RCS 状态保存、物理 ring dump、native stop 后 PERCTX/RCS-enable/EMR/CSB 工作。原 trampoline 恰好调用一次，RDI 的 this 未改；原 RAX 机器值在汇编中保持直返，只有 AL 被复制到遥测，不改变返回。旧 body 可逐字节还原。

参数关闭、profile 不匹配或 route 未被接受时均保留原 wrapper。启用要求请求、精确 profile、现有 routeAll 返回、patcher NoError 和非空 trampoline。保守退回 legacy 不等于修好了 shutdown；启动资格必须读取 requested/validated/enabled=1、error=0，而不能仅凭参数存在认定启用。

新鲜核验通过：全部 artifact hash、3 份源码清单、源码逆变换、UUID/SHA、strict codesign、导入集合相同；273 条告警与 direct 基线一致。已有 ASan/UBSan 测试二进制对两个精确 fixture 重跑：20274 次破坏拒绝、200000 分类样本、120 guard 差分（80 CALL→entry JMP、40 mode 尾 JMP）全部通过。这些没有执行 Apple native stop 函数体或硬件。主机入口执行覆盖绝对14字节 JMP；5/6字节形式的返回PC保留来自实际 Lilu 编码静态审查。

普通启动部署前还需：精确两文件 candidate/rollback 和完整305文件事务核验；保留原修复、direct LRCA 与风扇配置；启动后核验新UUID/完整参数/原生图像、六标记/除零保护、风扇被动和日常功能，以及 96 字节 stop 状态 ABI。正常启动若 power0/service-stop 计数为0，应明确写作“分类器已启用，硬件分支未触发”，不要为了计数强制卸载、关电或破坏上下文。

本构建基于 direct LRCA，**不含后来的 FW awake cutoff**；合并必须重新构建并核验 C854 的原有源码保持。即使启动资格通过，也未证明本机失败睡眠经过 power0/stop：native systemWillSleep 通知本身没有直接调用此 stop，历史 IOPower 树也未证明 accelerator PM 路线。任何后续手动睡眠须单独准备、先回退磁盘；无自动电源动作，不把此契约修复称为当前睡眠根因。

完整证据和条件见 `independent-review-20261103.json`。本次仅新增审查结果文件，不改源码或 EFI。
