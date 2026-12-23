# Linux 同机睡眠对照分析

输入实际为下载目录中已解压的 ASUS-LinuxSleep-20261028-023939Z 文件夹；未找到同名zip，因此本报告依据文件夹内实际读取的记录。原始UTC文件名保留；对应洛杉矶2026-10-27晚间。

## 已证实结果

SystemRescue内核6.18.41-1-lts，ASUS K3502ZA，BIOS K3502ZA.312，i5-12500H，物理GPU8086:46a6，内核驱动i915。
两轮从测试前到返回后启动ID均为cdd9e220-d2eb-4f4e-8555-6eb61e334751；用户均选择正常屏幕与输入恢复；成功计数0→1→2，失败计数无增量。

- s2idle：实际选择[s2idle] deep，日志153.612067 suspend entry(s2idle)，299.871252 suspend exit；请求UTC02:39:43，返回02:42:09。
- deep：实际选择s2idle [deep]，日志312.909042 suspend entry(deep)，313.510635 Preparing to enter system sleep state S3，Saving platform NVS memory，Disabling non-boot CPUs，Low-level resume complete，Restoring platform NVS memory，CPU恢复，Waking up from system sleep state S3，316.366192 suspend exit；请求UTC02:42:22，返回02:44:27。

S3阶段内核时间戳不按墙钟累计睡眠时间，不能因相邻底层日志时间接近就认定立即唤醒。结合墙钟、启动ID、完整进入/退出事件和用户观察，本轮S3成功有实机证据。
两轮结束均恢复s2idle。心跳首次可能在唤醒后才获调度，不是独立睡眠阶段标记。

## 与macOS对照

Linux FACP SHA256与已读取macOS FACP完全相同；LPIT也完全相同。FACP Flags0x23c4f5、LOW_POWER_S0_IDLE_CAPABLE=1。Linux deep实测成功表明此标志不能用作本机无S3的依据。
DSDT同为539567字节，原始差异15字节，对应11处_OSI→XOSI、2处PNLF→XNLF、GPIO一处_STA→XSTA以及校验和；未发现另行注入或改写_S3的证据。macOS还有额外SSDT，故不能把全部ACPI环境称为相同。
Linux12核/12线程；macOS当前hw.logicalcpu12、machdep.cpu.core_count12/thread_count12，但hw.physicalcpu4。只记录这一拓扑表示差异，不直接当作睡眠根因。

可排除“本机固件/硬件根本不能完成S3”的绝对判断，不能由Linux成功就宣称固件与macOS完全兼容。macOS剩余范围包括其驱动、XNU/CPU及设备电源转换、休眠镜像/内存恢复路径、ACPI兼容处理等；尚未锁定具体根因。
早期hwSaveNVRAM局部绕过已应用；最新原生prepareToExitWake曾正常返回，但后续系统睡眠仍失败。不能将Linux成功与光标故障合并解释。

## 下一轮仅改一项

重新读取macOS：正常config哈希526d915...，S2二进制a696d43...，已无-ngreenfbdpms，接电及电池hibernatemode均3；接电，standby1、standbydelaylow10800保持。
本机pmset手册说明hibernatemode3在初始睡眠保存内存镜像，0使用内存恢复；standby等仍可影响稍后的镜像策略。因此仅测试接电hibernatemode3→0，不声称已关闭所有未来休眠策略。
准备hibernate-control.py：test --ready备份所有当前pmset配置，只写pmset -c hibernatemode0并核对结构化差异，执行一次S2受控睡眠；after先收集新证据，再恢复原AC值3；restore只恢复AC值。电池及其他参数不改。不换驱动或EFI，不自动测试。工具尚未在本机修改真实pmset。

## 记录限制

case.json记录输出文件系统为/tmp tmpfs，与最初分发脚本的持久存储检查不同，不能声称那项保护在此次运行中生效。此次两轮没有重启且数据已复制到Mac，日志足够支持上述成功结果；未来需跨失败重启留证仍应使用持久存储。此差异不自动否定实际内核事件。
