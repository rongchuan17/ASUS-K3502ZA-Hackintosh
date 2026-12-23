# ASUS K3502ZA 临时风扇策略控制候选 v1

**状态：已安装并经用户正常重启加载。2026-11-02 已实测标准档 0 → 性能档 2 → 原档 0；用户确认风扇/出风明显增强。独立缓存读取验证表明，增强命令退出后约 30.7 秒由驱动自行恢复。临时增强和恢复功能已验证；精确 RPM 仍不可用。**

安装记录：`installation.json`。安装后核验：`evidence/post-install-verification.json`。物理 EFI 仅新增驱动目录中的 3 个文件、修改 `OC/config.plist`，没有删除或改写其他已有文件。

## 日常入口

双击本目录 `release/apps/` 中的应用即可使用。macOS 可能要求管理员认证，密码只输入系统窗口。

- [增强散热5分钟](release/apps/增强散热5分钟.app)：切到原厂性能档，累计清醒 5 分钟后恢复原档位。
- [恢复原档位](release/apps/恢复原档位.app)：提前结束临时增强。
- [查看散热状态](release/apps/查看散热状态.app)：刷新档位和固件温度；不显示未经验证的 RPM。

增强不会开机自动启动。当前测试已结束，系统处于原标准档 0，没有活动的临时增强。

本候选使用 K3502ZA 固件原厂的散热策略接口，提供“临时性能档—定时恢复原档”和手动恢复。不是指定 RPM/占空比的控制器。当前系统为 macOS 26.7.1，驱动注入限定 Darwin 25、x86_64。

## 实现与使用

驱动 `AsusK35FanControl.kext` 附加到已有 ATKD。对当前完整 DSDT 做长度、校验和和 FNV 指纹匹配，指纹不符拒绝加载。FNV 只用来防止型号/表版本意外不符，并非密码学认证；交付清单另记录 SHA256。

启动时只读取状态，不设置默认档位。不修改已有 SSDT、PS/2 映射、NootedGreen、SMC 插件、启动参数或电源设置。没有新增睡眠/唤醒回调或内核补丁。

所有控制命令要求 root，只允许固定的原厂策略接口 `WMNB`、设备 `0x00110019`，参数缓冲区为 20 字节。上游 Linux 对 VivoBook 这一接口定义：0 为默认、1 为静音、2 为性能；与部分 ROG 型号的编号不同。

加载成功后，在本目录使用：

```sh
sudo ./release/tools/asusfan status
sudo ./release/tools/asusfan boost 30
sudo ./release/tools/asusfan watch 40
sudo ./release/tools/asusfan restore
```

- `boost` 接受 30～600 秒。计时由驱动执行，命令行工具退出后仍计时。
- 时间以系统清醒时的 uptime 计算；睡眠期间不会消耗这段计时。没有承诺跨休眠、故障复位或固件异常的恢复保证。
- 每次开始前读取并保存原档位；当前已经是性能档时返回 `already-performance`，不创建无意义的切档。
- 到期和手动恢复都会先读当前档位。检测到其他控制器已经改变档位时保留外部选择，不覆盖它。
- 恢复失败保留原值，最多自动重试三次，随后报告 `RecoveryRequired`。需要保留并检查错误，不能当作恢复成功。
- 原厂 `FANL` 会改变整体散热/性能策略，可能同时改变 CPU 功耗。读回策略字段并不能独立证明 EC 的每项写入或实际风扇响应成功。
- 内核 v1 的原始 `CPUFanRPM` 字段来自固件原有 `EC0.FS_C(0)`；实测它在风扇明显变化时始终为 14，不能当作有效 RPM。更新后的工具将其重命名为诊断用 `UnvalidatedFirmwareFanValue`，并明确显示 RPM 不可用；日常应用不显示它。`ECReportedCPUTemperatureC` 来自 `RT_M()`，属于固件报告温度，不代表经外部仪器校准。

## 首次上机范围

先审阅 [配置差异](release/config.diff) 和 [清单](release/release.json)。准备的物理 EFI 改动仅两项：

1. 新增 `EFI/OC/Kexts/AsusK35FanControl.kext`。
2. 在现有 `config.plist` 的 `Kernel.Add` 末尾新增该驱动条目。

目标为外接 UMaster USB 分区，分区 UUID `44850DE5-5A93-43B2-AAC9-C455AF6047E4`；当前挂载在 `/Volumes/OC`。安装脚本每次按 UUID、USB 和外接属性核实，不依赖 disk 编号。它还要求现有 EFI 的 302 个文件与准备时完整清单一致，防止覆盖后来改动。

`manage.py check` 为只读；`install` 和 `rollback` 才写入 EFI。候选未加载时 `asusfan status` 返回明确的“未加载/未匹配”，工具不会自行安装或加载驱动。

现有交接说明要求新物理 EFI/系统驱动改动取得对应授权。用户已明确允许安装，并自行正常重启后回复“已重启”。本轮随后完成了下述两项运行验证；没有自动重启或睡眠。本机原有睡眠故障属于另一任务。

## 本机运行验证

原始记录：`cases/fan-20261102-a3a7d492/`。

1. 先读取实时基线：当前档位 0、没有活动租约，固件身份和档位有效，固件报告 CPU 温度约 58°C。一次 30 秒测试确认模式 2、保存原档 0，随后恢复 0 并保持稳定；23 个样本没有恢复错误。用户在性能档期间明确反馈“明显增强”。
2. 为排除状态刷新命令本身触发恢复的混淆，另做一次独立定时器验证：增强命令退出后只调用新工具的 `snapshot`，该分支不发送任何驱动命令。约 30.7446 秒后缓存显示租约结束、当前档位回到 0；33 个样本通过，不需要显式恢复命令。记录在 `timer-independent/`。

这验证了原厂策略切换、实际可感知的增强和独立自动恢复；不等于固定 100% 转速、自定义风扇曲线、精确 RPM 或功耗/温度改善幅度的验证。

## 验证结果与限度

- C++ 编译开启 `-Wall -Wextra -Werror`，驱动及工具完成 ad-hoc 签名和严格签名校验。
- 与驱动共用的策略代码经 AddressSanitizer/UndefinedBehaviorSanitizer 检查，21 个场景通过，包括部分写入失败、读回失败、恢复失败、外部改变档位及非法时长。
- 8 个安装/回退/拒绝场景在可丢弃的假 EFI 上通过，验证保留已有 GPU 文件、拒绝 EFI 或载荷漂移，以及写入异常回退。测试未操作物理 EFI。
- 命令行非法参数、无驱动状态等 7 项检查符合预期。
- 只读预检确认当前 DSDT SHA256 与候选一致，ATKD/EC0 服务路径存在，没有求值 AML。
- 312 个未定义链接符号中，311 个在本机 kernel 的外部符号中找到，剩下的 `IOACPIPlatformDevice::metaClass` 在当前 Boot KC 的 IOACPIFamily 中找到外部定义；驱动声明了该依赖。这不是运行时 ABI 或稳定性证明。
- 现有 ocvalidate 1.0.7 对原配置和候选均报告相同 12 项既有问题，候选未新增其检查发现。该工具只对应 OpenCore 1.0.7，本机没有完成与当前 OpenCore 版本完全匹配的全通过校验，不应表述为“ocvalidate 全过”。

首次加载、管理员控制请求、可感知风扇增强和实机定时恢复现已通过上述验证。精确 RPM、CPU 功耗变化和长期表现仍未验证。

## 回退

原始 config 字节保存在 `release/backup/config.plist`。安装和回退工具只接受清单中的已知状态，拒绝覆盖或删除后来未知改动。

正常卸载路线为：先 `asusfan restore` 确认临时档位已结束，再执行 `manage.py rollback`，随后由用户安排正常重启。回退会恢复原 config 并移除本次新增的完整驱动目录；磁盘回退不会即时卸载当前内核中已经加载的驱动。

若候选启动异常，从另一份可用引导进入系统后，恢复这份原 config 即可禁止下次加载新驱动。为避免与其他任务互相覆盖，回退前仍须确认 EFI 没有后续改动。

## 源码与参考

- `src/AsusK35FanControl.cpp`：仅原厂接口的 IOKit 控制服务。
- `src/LeasePolicy.hpp`：可注入故障测试的切档/恢复策略。
- `src/asusfan.m`：命令行控制和状态显示。
- `build.py`：仅使用已有本地 MacKernelSDK，不联网、不安装。
- `package.py`：仅在工作区准备候选和回退。
- `manage.py`：明确模式的目标核验及受限 EFI 事务。
- [Linux v6.18 VivoBook 设备编号](https://github.com/torvalds/linux/blob/v6.18/include/linux/platform_data/x86/asus-wmi.h)
- [Linux asus-wmi 模式映射](https://github.com/torvalds/linux/blob/master/drivers/platform/x86/asus-wmi.c)
- [Apple IOTimerEventSource](https://github.com/apple-oss-distributions/xnu/blob/main/iokit/Kernel/IOTimerEventSource.cpp)

候选驱动与工具为本任务新写代码；接口数值和调用约定参考上述上游及本机已有 DSDT，未复制原项目的整套 EFI 或驱动实现。
