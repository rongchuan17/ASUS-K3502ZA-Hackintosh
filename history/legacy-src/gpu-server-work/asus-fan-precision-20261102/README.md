# K3502ZA RPM 与精细调速：本轮成果及待验证事项

2026-11-02。**目前仍使用已实测的原厂三档控制驱动。精确 RPM 和独立 PWM 尚未实现。** 本目录准备了 v1.0.1 原始测速采样候选，已编译、签名及离线核验，未安装、未动态加载、未执行任何调速或电源操作。

## 为什么性能档有增强，却不一定很快

当前 `0x00110019 → FANL(2)` 更换的是原厂整体散热/性能策略。风扇仍按固件曲线随温度变化，也可能伴随 CPU 功耗策略变化。它不能承诺满转，更不能指定 4000 RPM。

## 找到的三个不同层次

1. **同系列粗分档控制。** [NBFC 的 K3502 配置](https://github.com/nbfc-linux/nbfc-linux/blob/2b8e31bf95b7f0c2e0d80adb6fd598be6edb8fc8/share/nbfc/configs/Asus%20Vivobook%20S15%20K3502.json) 把读写寄存器设为 236（0xEC）、控制值 0～9。它证明同系列已有更细控制的公开线索，不证明本机 BIOS 312 的接口和恢复行为相同，也不是实际 RPM 读数。配置未要求 reset；不能因此推断退出程序即自动恢复，或照搬到本机写入。
2. **华硕诊断 PWM/RPM。** [Windows 参考程序](https://github.com/Legend0fHell/FanControlPP/blob/f0f8104119923c6291df3d5277812211dc2dec7c/controller.cpp) 调用 `HealthyTable_FanRPM`、`HealthyTable_SetFanTestMode`、`HealthyTable_SetFanPwmDuty`。本轮离线核对其随附 DLL：RVA 0x52410 的 RPM 分支读取 table 2 的 0x34/0x33 并拼接两字节；RVA 0x52F20 的 PWM 分支发送 `DD 82 35 <duty>`。这与[独立协议研究](https://github.com/Keyitdev/asus-fan-control-ec/blob/38ddf4811bda3cbb9a8446c88c3ce93ecbdcebf8/HOW-IT-WORKS.md) 一致。该协议的表号/寄存器与 NBFC 0xEC、ACPI EC 邮箱地址不是同一命名空间，不能混用。尚未证实本机支持该诊断表。没有执行 DLL、移植端口写入或进入诊断手动模式。
3. **本机已有固件测速字段。** 实际 DSDT 的 ECW1 区域声明 F0TS/F1TS（16 位）、F0CS/F1CS（8 位）、PCPT（16 位）。已有 `FS_C` 对 F0TS/F1TS 做取反和除法；此前实际返回 14，当前启动缓存为 0。尚未证明它们是可靠测速，F0CS 也不能仅凭名字称为 PWM。诊断版只读取这些固定字段，先排查旧路径的原始输入。

## 已准备的采样版

- Bundle version 1.0.1；运行 Build `k35fan-v1.1-raw-telemetry`。
- Mach-O UUID `0FD6BD2D-A586-33B4-B259-10449659FD03`。
- 新增 root 命令 `asusfan telemetry`，只读取上述固件内存字段，并对 F0TS 再读一次，保留每次返回码及起止时间。输出始终明确 `RPMValidated=false`。
- 不扫描 EC 地址，不发读写邮箱事务，不访问私有端口，不进入手动风扇模式。原有临时性能档/恢复逻辑不变，新命令不会触发档位恢复；没有增加定时轮询或电源回调。
- 采样不是实际 RPM 接入完成。原始值仍可能不可用；需要与实际风扇响应和另一有效读数对照。
- `collect.py` 为加载后的一次五样本采集器，间隔 2 秒。它先被动检查驱动 Build，不匹配就拒绝，且不会切档。

## 备份、替换范围与回退

目标仍为 UMaster USB，分区 UUID `44850DE5-5A93-43B2-AAC9-C455AF6047E4`，本轮只读核对为 `/Volumes/OC`、USB、外接。

`release/efi-before-manifest.json` 记录当前 EFI 全部 305 个文件；`release/backup/` 保存当前完整风扇 kext 和 config。现有风扇 kext 与已实测 v1 的三文件哈希一致。当前 config SHA256 为 `3c09df02df79e24f3be44040f9fb906026615a85ef8143d41726fed93b60dd44`。

候选在 `release/payload/OC/Kexts/AsusK35FanControl.kext/`。预期只有两个文件字节变化：`Contents/Info.plist` 和 `Contents/MacOS/AsusK35FanControl`；CodeResources 字节相同，完整包严格签名验证通过。不需要更改 config、其他驱动或 SSDT。

安装前必须重新核对分区身份、完整当前清单及候选哈希。若其他任务改过 EFI，拒绝套用旧清单，重新核对差异。对应授权前不写物理 EFI。安装后由用户安排正常重启，不动态卸载当前已验证驱动。

回退只恢复 `release/backup/OC/Kexts/AsusK35FanControl.kext/` 的原三文件；原 config 仅作核对与备份，本候选不更改它，因此回退不应覆盖后来 config 改动。驱动磁盘回退后，仍须用户正常重启才切换实际加载版本。不得调用旧 v1 安装包的 rollback 去覆盖其他任务后续的 EFI 修改。

## 已完成核验

- `build.py` 编译启用警告视为错误，驱动和 CLI ad-hoc 签名及严格校验通过。
- 共享策略的 21 项故障注入测试通过；没有修改其策略代码。
- 6 项 CLI 校验通过，包括非管理员 telemetry 在发送请求之前拒绝。
- 相较当前实际安装的 v1，没有增加未定义内核链接符号。
- 只读预检再次匹配当前完整 DSDT SHA256 及 EC0/ATKD 服务路径；预检不执行 AML。
- 未进行新版本实机采样、精细调速、温度/噪音/RPM 标定或睡眠测试。原有睡眠故障不属于此候选修复范围。

详细来源及哈希在 `reference/*sources.json`，编译/验证记录在 `build/`、`evidence/`，源差异在 `release/*.diff`，精确替换清单在 `release/release.json`。

## 进一步达到精细控制所需的验证

先用采样版确认旧测速路径有没有可用数据；若没有，下一步评估华硕诊断表的只读版本/数量/RPM 查询及与系统已有访问的串行化，不能把其他机器的物理地址直接映射到本机。只有确认本机控制单位、自动/手动切换、可靠退出和错误恢复，再制作短时 60/80/100% 测试版本。温度曲线和目标 RPM 闭环都依赖有效反馈；不能用固件档位回读冒充转速验证。
