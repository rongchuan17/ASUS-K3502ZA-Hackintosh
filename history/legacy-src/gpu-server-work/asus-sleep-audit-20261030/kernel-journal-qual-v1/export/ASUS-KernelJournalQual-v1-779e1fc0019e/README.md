# 内核自有页面写入资格候选 v1

2026-11-01，Asia/Shanghai。**仅在工作目录构建，尚未安装或实机验证；没有睡眠授权，也没有睡眠修复结论。**

上一轮已证明：UEFI 创建的一页已知内容，沿用户确认的普通重启路线完整读回。本轮要增加的独立证据是：**内核真正写入、刷新并持有的自有 wired 页，能否在同类正常重启后读回**。旧地址 0x13fad000 不参与本候选，不映射旧固件地址。

## 唯一功能变化及扰动

新增 ASUSJournalWrite.kext 和 `-asusjournalqual` 开关，匹配已发布的 IOPMrootDomain 服务。只有该开关存在、BootSessionUUID 有效且本启动尚未尝试过时，才在普通 start 上下文申请一次 4KiB、低于 4GiB 的非 pageable IOBufferMemoryDescriptor。通过原始物理段首尾、连续长度、容量、对齐和虚拟地址范围检查后，才写入本 case 的模式，CLFLUSH/MFENCE 刷出，再发布只读描述信息。

原生 BootSessionUUID 属性已与本机 kern.bootsessionuuid 交叉核对一致。资格页面只编码唯一 case；实际 boot UUID 在独立预检回执中绑定，不冒称此页面已经是阶段日志 v2。

模块全程持有这一个 prepared buffer 的引用至 reset。IOService 停止只撤回 Ready；模块拒绝热卸载，使拥有者不会在预检后释放页面。失败分支清理自己的分配，不重试选址。新增模块映像、元数据、IOService 子节点和 4KiB 页面会改变普通启动的内存布局/时序；它没有 PM 注册、定时器、native Hook、RTC/NVRAM/端口或 GPU MMIO 访问。

BCS、UI、D13TC2、NVRAM 绕过、GGTT 保护及现有 NootedGreen 二进制保持原基线。系统驱动、pmset 和原有 RTC 保护均不在变更中。

## 候选文件和配置差异

具体哈希、目标路径、备份及配置语义差异见 candidate-manifest.json。拟写入只有：

- OC/config.plist：增加一条 Kernel/Add 和一个 opt-in 参数；限制到当前 Darwin 25.6.0。
- OC/Kexts/ASUSJournalWrite.kext：新增签名后的三文件 bundle。
- UMaster 根目录的一个新工具目录：含独立 reader、case 和解码器。没有 UEFI Seed 程序，也没有自动运行脚本。

本 case 是 `779e1fc0-019e-42f9-94a9-7e1d0d8cbdab`。描述/读取文件分别为 `ASUS-KJ-779e1fc0019e-DESC.bin`（64 bytes）和 `ASUS-KJ-779e1fc0019e-READ.bin`（4264 bytes），已存在则拒绝覆盖。

原 EFI 的 290 个文件有独立内容快照。OC 版本尚未完全确定；1.0.7 validator 若对两份配置报同样既有问题，只能说明未增加这些检查问题，不能声称全部通过。

## 需要另获批准的完整操作范围

只有用户同意本候选后才安装；此前两次普通重启授权已经用于上一轮，不复用。

1. 安装前默认只读预检，重新确认 UMaster 的分区 UUID、USB 祖先链、全部基线文件和新目录/输出不存在。获准后只增加上述文件并替换 config，保存写前/写后清单。不自动重启。
2. 用户手动正常重启，从 UMaster 进入 macOS。核验加载模块 UUID、Ready、case、BootUUID、原始段描述、实际参数及六项原有修复标记；请用户确认日常功能。缺任一项就结束本轮，不做睡眠。
3. 资格通过后，由助手将驱动生成的描述复制到 UMaster，并将磁盘 config 原字节恢复为本轮备份的基线。这项对应写入也须包含在本轮授权内。运行中的模块仍持有它自己的页；文件回退不会热卸载模块。新增 bundle 留作未启用副本，不再由下一启动的基线 config 注入。
4. 用户第二次手动正常重启，直接进入原有 UEFI Shell，运行新工具目录的 AsusKernelJournalRead.efi 一次。它只会在目标当前为空闲 conventional RAM、成功认领且再次验证归属后读出；随后释放认领页。失败即结束，不扫描地址、不重试。返回 macOS 应已经加载原基线。
5. 归档并独立解码，绑定写入启动 UUID、用户确认的直接 UEFI 顺序及之后基线启动身份。匹配才能取得“内核写入普通重启留存”有限资格；不匹配可能是固件/分配器/停机流程改变，不能据此推定睡眠根因。

整轮需要两次新的**用户手动普通重启，零次睡眠**。所有脚本不调用电源操作。若首次启动不合格，优先恢复磁盘基线配置，不以睡眠试错。

## 回退与停止

安装前完整备份已准备。安装后或首次启动异常时，按备份 config 原字节恢复；只处理本轮新增 bundle 和工具目录，不改 NootedGreen。运行中的模块不热卸载，之后经同意的正常重启加载原配置。若无法进入 macOS，可使用已有可用启动环境恢复备份 config，再按约定启动。不要在不清楚目标的情况下覆盖整个 EFI。

首次正常启动资格通过后，步骤 3 会在第二次重启前恢复 config，因此 reader 后直接回原基线。原 case 的两个证据文件完整保留；新 case 单次完成后同样保留归档。

## 仍未解决的低层约束

精确本机 kernel 映像中，acpi_sleep_kernel 分支在 0xffffff80004e3502 切换到 IdlePML4，之后才在 acpi_sleep_cpu 内调用平台 callback。已离线复核五处字节；这不是本轮实际选了 S3 的证据。

普通 start 时地址可访问，不能自动证明该 CR3 下的模块代码、栈及 buffer 可访问。本候选没有在这个窗口写数据。下一阶段须补齐 IdlePML4 与 kernel pmap 的映射关系、具体 probe 边界、取消/错误路径和记录提交次序，再准备真正的阶段探针。即使本资格通过，也不能自动安排睡眠。

参考的 [Apple IOBufferMemoryDescriptor 实现](https://raw.githubusercontent.com/apple-oss-distributions/xnu/main/iokit/Kernel/IOBufferMemoryDescriptor.cpp) 仅用于 API/所有权理解；本地 SDK、精确内核和当前已加载 NG 的符号对照记录在 build-audit.json，未用上游版本替代本机代码。
