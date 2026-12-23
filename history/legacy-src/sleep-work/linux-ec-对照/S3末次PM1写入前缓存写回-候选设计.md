# S3 末次 PM1 写入前的缓存写回

2026-11-05。离线比较并核对正在运行的映像 UUID。候选于 16:29 构建并安装，等待普通启动验证。构建和安装记录位于 work/s3-cache-flush-20261105。

Linux v6.18 的 ACPICA Legacy Sleep 对 S3 在第一次 PM1 控制写入之后、带 SLP_EN 的第二次写入之前执行 ACPI_FLUSH_CPU_CACHE。x86 裸机定义使用 WBINVD。参考 [Legacy Sleep 实现](https://github.com/torvalds/linux/blob/v6.18/drivers/acpi/acpica/hwsleep.c#L93-L120) 和 [x86 定义](https://github.com/torvalds/linux/blob/v6.18/arch/x86/include/asm/acenv.h#L14-L26)。本机 Linux 采集使用 6.18.41，既有 trace 未观测 WBINVD 指令本身。

本机当前 XNU UUID 1291D44A-C0CD-3AC7-A9E4-CA2749B33959，AppleACPIPlatform UUID 3426DAF3-5DEF-398B-A83C-6CA92D3E1689，与归档 KC 匹配。XNU 在安装唤醒引导程序后已有 WBINVD，位于保存睡眠 CPU 上下文之前。Legacy Sleep 较早调用的 pal_machine_sleep 在该 XNU 映像中直接返回 0。两次 PM1 控制写入的成功路径之间没有显式缓存写回或其他调用。

- 第一次调用位于 0xffffff80014b5b53，第二次位于 0xffffff80014b5b9a。两者原目标均为 0xffffff80014b56b8。
- 第二次调用原指令是 E8 19 FB FF FF。Legacy Sleep 在入口将实际状态从 EDI 保存到 R14D，直到第二次调用后才可能覆盖。
- 历史 RAM journal 的 CLFLUSH 只处理记录缓冲区。NootedGreen 既有 WBINVD 位于 GPU 路径。历史档案未发现只在末次 PM1 写入前做整缓存写回的对照。

候选只重定向第二次调用。安装时验证映像、调用点上下文、原调用目标、运行地址与 rel32 可达性。无栈汇编入口只在 R14B 为 S3 且 PM1A 含 SLP_EN 时执行一次 WBINVD，随后尾跳原函数，保持原参数、返回地址、返回值和两次 PM1 写入顺序。缺少校验条件时保留原指令。原函数入口偏移 12 已有 RIP 相对指令，本候选无需通用长跳板搬运该入口。

先隔离构建和验证实际跳转，再进行普通启动资格。实机睡眠需另行同意，成功标准是超过原故障窗口后唤醒、boot ID 不变且日常功能正常。若仍仅留下 0x1F，最多判定本候选未修好睡眠。普通启动可证明安装了重定向，但故障现场没有证据时不能判定执行了新增 WBINVD。硬件或固件可能还有其他缓存处理，本差异不是根因证明。

安装追加参数 -ngreenasuss3flush。候选 UUID 841317D2-BE7A-377D-8BCE-F81ECCCE9B99。启动后以 IORegistry 的 asus-s3-cache-flush-state 核对重定向结果。安装前文件已保存在 UMaster 根目录 ASUS-S3-FLUSH-ROLLBACK-20261105，回退时恢复备份 config.plist 和 NootedGreen。晚期页表尚未对新映像实机核对，普通启动也不会执行 WBINVD 路径。

实机结果：普通启动核对通过，重定向状态 applied。16:36:13 进入睡眠，16:36:49 新内核启动，失败码仍是 0x1F，GEN_PMCON_A 仍为 0xd8da3879。未修复睡眠，且没有取得晚期跳板实际执行的证据。16:42 已恢复测试前 EFI，运行中的候选要到下次启动才卸载。见 work/s3-cache-flush-20261105/sleep-result.json 与 restore-receipt.json。
