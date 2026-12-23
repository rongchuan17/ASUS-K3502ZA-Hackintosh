# S2 睡眠阶段取证（不是睡眠修复）

S1加速测试已确认NVRAM局部绕过实际应用，仍睡死。无加速对照中TGL和NootedGreen确实未加载，但 .Display_boot / IONDRVFramebuffer 阻止系统睡眠，随后触控板活动使其回到亮屏。因此无加速对照不支持“GPU关闭后能正常睡眠”的结论，也不能排除GPU路径。

S2基于S1（即已验证光标v10+补丁状态发布），只新增固定128条RAM轨迹。四个prepareToEnter/ExitSleep/Wake函数分别记录入口、原生返回、包装返回；setFramebufferPowerState记录调用请求、原生调用及返回、现有fake分支返回。已有原生调用、状态强制为4、BLC行为、NVRAM局部绕过和光标/亮度逻辑均保持。记录不读写MMIO，不分配内存，不等待，不写NVRAM或磁盘。使用现有ASUS启用条件，无新增boot-args。

IORegistry根属性asus-sleepdiag-build=s2-v10-base，asus-sleepdiag-trace-s2为5152字节OSData共享静态缓冲区。记录含序号、uptime_ns、FB索引、现有内存电源状态、生命周期状态、事件详情。共享缓冲区可能正在变化；解码器丢弃未提交/不一致记录，不能把快照视为全系统原子快照。

测试前启动最长180秒的只读采集进程，每200ms读取根节点轨迹、约500ms读取dmesg中电源相关行；有新记录时尽快落盘。它不持有电源断言、不设定时唤醒、不装后台服务、不触发第二次睡眠。用户态停止运行后不能继续落盘，故最后一条记录只说明已看到该阶段，缺少后续不能证明该函数没执行，也不能据此单独定位挂死。诊断采集仍可能轻微影响时序。

## 下一次测试

安装程序会保留S1+control完整EFI，安装S2并恢复normal加速config；不改pmset。需要用户保存工作后手动重启，不自动重启。

重启后先确认光标、亮度、声音正常，然后运行本目录：

```bash
python3 sleep-case.py sleep --ready
```

脚本先保存基线，并确认配置哈希、S2加载UUID、build、NVRAM绕过applied及轨迹可读；若有系统睡眠阻止者，或实时采集未就绪，则不会请求睡眠。成功后写测试标记，再只请求一次睡眠。

命令执行后不要碰键盘、鼠标或触控板，等约45秒，短按一次电源键尝试唤醒。不要用长按电源当作唤醒。若无反应，记录是否Caps Lock有反应、是否自动重启；必要时长按强制关机恢复，并说明是手动强制重启。

无论正常唤醒还是重启恢复，都尽快运行：

```bash
python3 sleep-case.py after
```

它优先采集dmesg，再读取当前轨迹及新报告并比较boot-session UUID；完成后通知尚存的采集进程停止。tests下会保存before、live和after。新增报告扩展包含.panic/.ips/.gpuRestart/.shutdownStall及sleep相关文件。

## 回退

rollback-to-s1.py 恢复S1驱动与正常加速config，再手动重启。正常光标v10完整回退仍可通过父目录rollback-status-kext.py，但其只接受S1身份；从S2应先回到S1，不能强行跳过身份检查。

不要继续用父目录S1脚本进行S2测试，它的UUID检查会拒绝；使用本目录脚本。

目前仍无成功完成睡眠/唤醒的实机确认；本轮不改变ACPI/USB、BIOS、pmset或GPU电源策略。
