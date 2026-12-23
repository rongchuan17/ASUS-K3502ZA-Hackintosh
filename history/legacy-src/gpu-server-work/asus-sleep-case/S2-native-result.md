# 2026-10-27 原生 framebuffer 对照与 ACPI 取证

测试 S2/tests/test-20261027-101944；用户确认仍为自行重启。
实际boot-args含-ngreenfbdpms，测试模式native-framebuffer-power。
实时seq11-16依次为FB0 Wake→Doze请求、原生调用、prepareToExitWake入口、原生返回、包装返回、framebuffer原生返回。prepareToExitWake耗时约373ms，原生返回时lifecycle=4，framebuffer返回IOReturn0、power=1。
因此本次该原生调用已返回，没有在这一调用中重现早期保留虚函数槽panic；不能由单次返回宣称原panic已永久消除或整个GPU睡眠路径正常。
心跳及dmesg仍记录到约10:20:24；10:20:22记录进入系统睡眠，10:20:59为新启动，10:21:14导入0x1F。缺少用户态后续记录不独立证明挂死位置。
新GPU Reset报告时间10:22:32，在新启动之后，不能直接归属上一轮睡眠失败。

与默认fake分支对照，两者均失败；不能认定fake分支是唯一根因，亦未排除后续GPU、内核、设备电源或ACPI路径。
实验结束后恢复正常config（撤回唯一参数-ngreenfbdpms），保留S2二进制与所有ASUS修复，不改pmset。恢复磁盘配置需下一次启动macOS生效。

## 新的本机ACPI证据

通过IORegistryEntryCreateCFProperty直接读取AppleACPIPlatformExpert的"ACPI Tables"，成功取出本机当前OS可见表；此前ioreg枚举未列出该动态属性，不能当作表不存在。
使用本机Hackintool附带iasl 20250807独立反汇编DSDT成功。合并外部表反汇编遇到重复命名对象，仅是工具装载结果，不应当作本次运行时ACPI错误。
FACP长度276，checksum0，Flags=0x23c4f5，LOW_POWER_S0_IDLE_CAPABLE=1，HW_REDUCED_ACPI=0；PM1aControl=0x1804。
DSDT checksum0，_S3 package={5,0,0,0}（DSDT.dsl:7228），_PTS在7249，_WAK在7262。
_PTS调用XPTS、OEMS、TPM.TPTS、MC.NPTS、RPTS、LPCB.LPTS。XPTS/OEMS为空；LPTS设置SLPE；RPTS涉及平台、TPM、USB等分支，尚无实测调用故障证据，不修改这些方法。
FADT声明S0 idle能力不等于无S3；_S3存在也不证明S3可用。当前导出表可能已受OpenCore影响，不能称为原始未修改固件。

用户确认Windows和Linux睡眠唤醒正常，目前有Ubuntu Live USB。下一步先读取Ubuntu/sys/power/mem_sleep与实际suspend entry日志，明确已成功的是s2idle还是deep（ACPI S3），再决定macOS下一项单变量实验。
参考：Linux官方System Sleep States https://docs.kernel.org/admin-guide/pm/sleep-states.html ；UEFI ACPI FADT flags https://uefi.org/specs/ACPI/6.5/05_ACPI_Software_Programming_Model.html ；读取API参考MaciASL上游MaciASL/iASL.m。
