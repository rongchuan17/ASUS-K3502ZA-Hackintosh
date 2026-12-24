# ASUS K3502ZA (Vivobook 15 OLED) Hackintosh

华硕 **ASUS K3502ZA** 黑苹果完整配置、自研源码、OTA 恢复套件、验收报告与排查文档仓库（公开脱敏版）。

> [!IMPORTANT]
> 本仓库已对 `PlatformInfo` 敏感标识（`SystemSerialNumber`、`MLB`、`SystemUUID`、`ROM`）及运行态日志中的硬件 UUID / 序列号进行**严格脱敏**。使用 `EFI/` 前，请务必使用 [GenSMBIOS](https://github.com/corpnewt/GenSMBIOS) 或 OpenCore Auxiliary Tools 生成你自己的 `MacBookPro16,2` 三码并填入 `EFI/OC/config.plist`。

## 当前版本状态

| 状态 | 基线 / 补丁标识 | 说明 |
|---|---|---|
| **已封版日用基线** | `ASUS-K3502ZA-20261224-v33` | 适用 macOS 26.7.1（25G241）；`EFI/` 已更新为 **`NootedGreenK3502ZAV32PreemptWaFix2.kext`**（`1.32.4`，UUID `773173F1-C8D6-37EA-B5FC-F884096C1090`，含 `259` `V32WaitFix`、`260` `TimeCriticalDelayTillVBL` 32 位下溢死锁修复 + 全通道只读 `IDX-TIMEOUT` 日志、`261`–`262` RCS 抢占策略一致性与 `LookupPatchPlus` 模板/覆写修复），活跃内置引导分区迁至 `/dev/disk0s1`，用户态更新至 `libv9av1_autoload.dylib v6.5` / `libv9mtlinitfix.dylib v4.48`（其余 7 项维持 v32）；开机 30 分钟 **0 `.gpuRestart` / 0 `.spin` / 0 `.panic`**（待续观察 S0ix 睡醒与长时浸泡）。 |
| **已封版历史基线** | `ASUS-K3502ZA-20261223-v32` / `20261221-v31` | `v32`（`V32AuditFix`）及 `v31`（`V30AuditFix`）说明、机器清单、校验清单与运行态记录仍完整归档保留。 |

## 目录结构

```text
.
├── EFI/                        # v33 精简启用版 OpenCore EFI（34 个顶层 kext bundle / 36 项启用条目，config.plist 已脱敏）
│   └── OC/
│       ├── ACPI/               # 13 张 ACPI 补丁表
│       ├── Drivers/            # 4 个 UEFI 驱动
│       ├── Kexts/              # 仅保留当前启用 kext（已剔除历史回退副本，清单见 DISABLED_KEXTS_NOTES.txt）
│       ├── Resources/          # OpenCanopy 资源
│       ├── Tools/              # OpenCore 工具
│       └── config.plist        # 已脱敏配置（请自行替换三码）
├── tools/
│   ├── ota-restore-v5/         # OTA 更新后一键校验与复原套件 v5.0（k3502za_ota_restore.sh / verify_files.py / gpu-files.json）
│   ├── archive/                # 文档归档检索与校验工具
│   └── v32-verify/             # v32 校验辅助脚本
├── docs/
│   ├── baseline/               # 总入口、v31 基线说明与机器清单 JSON
│   ├── acceptance/             # v19–v31 全部验收报告、实机日志与跑分 JSON 汇总
│   ├── maintenance/            # 各版本封版记录与维护交接文档
│   ├── timeline/               # 完整探索时间线、模块状态与未解决问题台账
│   ├── post-v31/               # 250–255 审计、修复、部署与重启验收报告（含 V32AuditFix）
│   ├── wifi/                   # ForbiddenItlwm 热点排查与修复记录
│   ├── backlight-fingerprint/  # 键盘背光接口与移植说明
│   ├── chat-index/             # 历史排查会话元信息索引（公开仓库不含原始聊天正文）
│   ├── file-index/             # 完整本地归档的文件地图与统计
│   └── misc-audits/            # 其他独立审计报告
├── runtime/                    # v31 及历史运行态采集（已脱敏）
├── checksums/                  # 原始 v31 基线 SHA-256 校验清单留档
└── src/                        # 自研组件纯文本源码、补丁与脚本（排除构建产物与大二进制）
    ├── backlight/              # 键盘背光用户态与内核工具
    ├── fingerprint/            # FT9366 指纹识别工程
    ├── ft9366-prelogin/        # 登录前指纹集成
    ├── k3502za-backlight-prelogin/
    ├── k3502za-system-hotkeys/
    ├── k3502za-builtin-defaults/
    ├── s0ixstandby/            # S0ix 睡眠唤醒实验与脚本
    ├── f1-mute/                # F1 静音功能键服务
    ├── asus-dmic/              # 数字麦克风工程
    ├── asus-camera/            # 摄像头工程
    ├── asus-fan-control/       # 风扇控制工程
    ├── v31-250-audit-fixes/    # 250 三次审计修复源码与补丁
    ├── v31-252-fixes/          # 252 独立审计修复源码
    ├── v31-253-kpifix/         # 253 内核 KPI 符号修复源码
    ├── v32-255-audit-fixes/    # 255（V32AuditFix）修复与验证脚本
    └── v33-262-preempt-vbl-fixes/ # 259–262（VBL 下溢守卫、全通道超时诊断、RCS 抢占策略修复）源码补丁与单测
```

## 快速入口

- **基线说明与恢复**：[docs/baseline/v33-基线说明.md](docs/baseline/v33-基线说明.md)（历史：[v32](docs/baseline/v32-基线说明.md)）
- **完整总入口**：[docs/baseline/00-从这里开始.md](docs/baseline/00-从这里开始.md)
- **探索时间线**：[docs/timeline/完整时间线.md](docs/timeline/完整时间线.md)
- **最新 v33 / V32PreemptWaFix2 核验**：[docs/maintenance/20261224-2100-v33基线封版与V32PreemptWaFix2实机核验.md](docs/maintenance/20261224-2100-v33基线封版与V32PreemptWaFix2实机核验.md)
- **OTA 复原脚本**：`tools/ota-restore-v5/k3502za_ota_restore.sh`（先 `--dry-run` 只读预检，再 `sudo ... --apply`）

## 隐私与排除说明

为符合 GitHub 仓库体积规范并保护隐私，本仓库**未包含**：
- 个人原始三码（`SystemSerialNumber`、`MLB`、`SystemUUID`、`ROM` 已脱敏为占位符）
- 历史大体积系统图形二进制快照（`/Library/GPUBundles` 与 `xe.bundle` 备份、历史回退 kext、本地编译产物、`*.sqlite3` 全文索引）
- 原始 AI 聊天记录正文（仅保留 `docs/chat-index/` 元信息索引）
- 任何钥匙串、凭据数据库或生物识别模板

## 致谢

本项目基于并受益于以下开源社区项目与工具（各自版权归原作者所有）：
- [OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) & Acidanthera kexts (`Lilu`, `VirtualSMC`, `AppleALC`, `WhateverGreen`, `RestrictEvents`, `NVMeFix`, `BrightnessKeys` 等)
- [ForbiddenItlwm](https://github.com/retropineaple/ForbiddenItlwm) & IntelBluetoothFirmware
- [VoodooI2C](https://github.com/VoodooI2C/VoodooI2C) / VoodooPS2 / USBToolBox
- NootedGreen 社区相关工作
