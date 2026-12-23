# CSB ForceWake v9z 安装回执与待重启验收

用户已明确授权安装；macOS 管理员执行完成。

- 安装时间：2026-12-10 17:03:03；独立回读：17:03:54。
- 按 GPT UUID `9C84351A-3C37-40DE-897C-8AA97861A58B` 核对内置 EFI。
- 启用条目改为 `NootedGreenK3502ZACsbFwV9z.kext`，仍为 36 项启用 kext；boot-args 与其他配置语义不变。
- 新内核包含之前 v9y 的 CCS 修复及本次 CSB HWS 无效指针 ForceWake 引用修复。
- 新内核 UUID `E06FABEB-2573-3D19-8665-A3AF4C9B62B6`，SHA-256 `757bf78aba94a43c92e4e16e1ec7c00a8bdcaa4a5f48f74ef49dd9ebad0f2897`。
- 新 config SHA-256 `deae14611dc6b8c7bec409df13c7adec087897c29309b9eb8893462366be458a`。
- v9y、额外 v9x、原 EFI 配置与独立 v9y 完整副本均保留；独立回读 7/7 项通过。
- mtl4.7/HDR4.4 在用库未修改。用户态异常修复候选未安装。
- 未自动重启、注销或强制睡眠。EFI 写入通过不等于新内核已加载或 RCS 已根治。

原始回执：[独立 EFI 回读](csb-reset-forcewake/deployment/installed-EFI-verification.json)。

正常重启后使用 [v9z 专用只读核验器](csb-reset-forcewake/deployment/verify_loaded.py) 检查精确 UUID、构建标记、`xe-ccs-gather-fw-balance=1`、`xe-csb-pointer-fw-balance=1`、实际 HWS/MMIO 模式及所有引擎故障记录。随后继续真实 GPU/应用及睡醒验收；旧 RCS 事故维持 open。

此前未完成的正常 CSB 事件离线回归已补齐：336 组原版/修复版比较、每版 888 条四类事件处理回执一致；原有 216+216 指令分支案例和 499 签名变异拒绝仍通过。真实事件处理叶节点和硬件时序仍需运行态验收。
