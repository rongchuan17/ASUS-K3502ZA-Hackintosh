# ASUS K3502ZA 睡眠独立诊断 S1

本案与光标修复分开。当前没有睡眠/唤醒修复成功的结论。

## 本机读取结果（2026-10-27）

历史五份报告均已找到并读取。早期明确panic为Kernel-2026-10-25-213752.panic，栈包含prepareToExitWake → hwSaveNVRAM+0x16a → IODTPlatformExpert保留虚函数槽。
该panic中的NootedGreen UUID为FEFD7933-7B1B-3194-8C15-7BB516D1F426，不能拿它代表后续带绕过补丁的启动。
后续报告的加载UUID曾为2BC7F537-8688-3D9C-A70F-8F5CB908916F；00:00:15睡眠请求、00:00:46新启动、00:01:03导入0x1F失败记录的时间线已重新核对。
这些仍不能定位重启究竟发生在进入睡眠还是唤醒阶段。

接手时当前启动UUID是3784A38D-4E76-360E-AC99-5FDD9D8CA040（已验证的光标v10）。
实际boot-args与EFI配置相符，仍有swd_panic=1和-ngreenasusnvramfix。
当前pmset -g custom只列出AC配置，其中hibernatemode=3、standby=1、sleep=1；保存了原始输出，没有改值。
当时PreventSystemSleep和PreventUserIdleSystemSleep均为0，存在ExternalMedia和USB kernel assertions及IODisplayWrangler。这些不是本案睡死根因的证明。

## 源码相关事实

当前源码在-ngreenxefix存在且-ngreenfbdpms不存在时，默认在部分FB0电源转换中只处理背光并更新状态，跳过该次原生Framebuffer电源调用。
另外，prepareToEnter/ExitSleep/Wake包装仍调用原生函数，并有返回后强制状态4的逻辑。
这些已有实验路径会影响阶段判断；本轮不修改它们，不因发现源码行为就认定它们是本机故障根因。
OLED使用AUX亮度，不能把旧式BLC寄存器写入等同于OLED已实际熄屏或系统已睡下。

## 为何增加S1

当前统一日志中没有找到本次ASUS-SLEEP应用标记，dmesg需要root且早期内容可能已经覆盖。
源码、参数和二进制存在仍不能证明运行时补丁应用。
S1只在原有补丁检查/应用分支中，向IORegistry根节点发布build及state属性：

- asus-sleepdiag-build = s1-v10-base
- asus-sleepdiag-nvramfix-state = applied / patch-failed / signature-rejected / not-requested

没有修改睡眠、亮度或光标函数；没有增加启动参数、计时器或后台服务。
完整编译和签名验证已通过。它仍需要重启后验证加载UUID和运行状态，不能声称已实机验证睡眠。

## 首轮受控测试

保存工作后手动重启。保持相同电源、显示模式及外设；不要先拔掉可能包含启动EFI的磁盘。
确认桌面、光标、亮度和声音正常，然后运行：

```bash
python3 sleep-case.py sleep --ready
```

此命令先采集本次启动基线，并验证S1 UUID与nvramfix=applied；不通过时不会请求睡眠。
通过后落盘保存测试ID、UTC/本地时间、单调时钟、boot-session UUID以及故障报告清单，再请求一次睡眠。
约30秒后短按一次电源键尝试唤醒。记录屏幕、Caps Lock辅助反应和是否自动重启。
pmset命令返回本身不证明睡眠或唤醒完成；报告的Sleep行也不独立证明硬件已完成睡眠。
若睡死需强制重启，重新进入系统后应尽快运行下面的after，不要先反复尝试睡眠：

```bash
python3 sleep-case.py after
```

after先抓dmesg，再收集加载身份、电源历史与新增报告，并比较boot-session UUID；不自动触发第二次睡眠。
报告保存在tests/test-时间/before及after-时间内。新增文件只表示新增证据，仍需解析实际panic时间/加载UUID，避免把延迟导入的旧panic当成本次故障。
收集需要在本机终端通过sudo认证；不要在聊天中提供密码。

若只想收集而不测试：python3 sleep-case.py collect。

## 无实验GPU加速对照（已准备，尚未启用）

config-control-no-gpu.plist仅相对normal配置做三项关联变更：撤去IGPU device-id、撤去AAPL,ig-platform-id、禁用Kernel/Add的NootedGreen。
其余ACPI、USB、CPU、音频、启动参数和pmset均保持不变。这是“实验GPU栈开启/关闭”这一个对照因素，不是单个寄存器变更。
本机TGL accelerator的PCI匹配为0x9a498086，TGL framebuffer为0xff208086/0x9a498086/0xa7a08086；物理46A6不在这些匹配项中。
不能只禁用NootedGreen而保留9A49仿冒，否则可能让未修补的TGL驱动接管GPU。

首轮证据分析后再启用对照：

```bash
python3 select-config.py control
```

手动重启。非加速模式可能暂时失去AUX亮度和光标修复，并有低帧率，这是对照环境的预期差异，不代表原修复丢失。
sleep-case.py会验证NootedGreen/TGL未加载且IntelAccelerator不存在，才允许标记睡眠测试。
无加速对照成功只说明故障依赖实验GPU栈及其伴随路径，不单独锁定某个函数；对照失败则继续查系统级电源与设备路径。

恢复正常加速配置：python3 select-config.py normal，然后手动重启。
选择配置脚本会校验当前配置哈希；发现额外改动会拒绝覆盖。

## 完全回到接手前光标v10

完整EFI及pmset原始配置保存在baseline-20261027，EFI副本已逐文件核对。
rollback-status-kext.py恢复原v10 Kext及normal配置，不修改pmset。需要手动重启。
不直接关闭cursordiag，当前光标修复仍依赖该路由。

本轮未实施上游升级、ACPI/USB补丁、BIOS修改或批量电源参数调整。
