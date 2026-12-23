# K3502ZA PM1 提交与早期恢复探针

这是一轮用于选择修复位置的诊断。目标是在同一次 macOS 睡眠失败里确认 CPU 向 PM1 提交了什么请求，以及 XNU 是否执行到固件恢复专用路径。

## 同轮采集 PM1

`config.pm1-wake.candidate.plist` 在当前 OC 配置副本中加入两个默认关闭的条目。启用 `K3502ZA native PM1 outw marker (25G241)` 和 `K3502ZA early XNU wake marker (25G241)` 可做双点采集。只做原来的恢复探针时可继续用 `config.candidate.plist` 和七字节协议。

PM1 条目匹配 `_ml_port_io_write` 的 16 位分支。精确匹配窗口覆盖跳转及其所有落点，由同一条 OpenCore 补丁应用。只在 I/O 端口 `0x1804` 且待写值含 `SLP_EN` 时记录原始 16 位值。记录前先清高字节的有效标志，再写低字节和带 `SLP_EN` 的高字节。原生 `outw` 用原端口和值执行一次，随后回到原来的收尾地址。其它端口或未置 `SLP_EN` 的 16 位访问不写 CMOS。新增记录位于 `0x76–0x77`，和 `0x78–0x7E` 的轮次与恢复标记一起读回。

若本轮提交的是已见过的 `0x3401`，Linux 输出的 `pm1` 会包含 `"state":"pre-outw"`、`"port":"0x1804"`、`"width_bits":16`、`"value":"0x3401"`、`"slp_typ":5`。这表示 CPU 到了执行该指令前的最后记录点。现有补丁的读数来自 macOS，BIOS 的两次 SMM 读数仍需在 SMM 中分别采集。Ubuntu 无法从复位后的 PM1 寄存器还原这两次读数。

## 候选的实现

适用于 macOS 26.7.1 build 25G241、Darwin 25.6.0 和本机已核对的 BootKC。生成器按 SHA-256 和完整的 35 字节序列确认当前集合，原始序列在本机文件中唯一匹配，偏移为 `0xEA25D`。OpenCore 条目同样要求原始字节精确命中。

插桩位于 `_acpi_wake_prot_entry` 内，原生代码已经恢复 CR3、GDT 和段寄存器，并切换 GS。它还没到与普通回调返回共用的恢复栈代码。用一条 RIP 相对加载代替原有的 LEA 加间接加载，再把 TSS 描述符字节写入等价改为 `[RDX+0x45]`，腾出空间给 CMOS 写入。原来的 `LTR`、恢复 RSP 和后续恢复寄存器保持在原地址。额外指令只用即将恢复的 AL，无栈访问、函数调用、MMIO 等待或信箱事务。

选用 `0x72/0x73`，它在这代 PCH 的路由取决于 `RC.UE`。配套 Linux 工具先比较低 CMOS 的 `0x60–0x7F`，再试写一个本探针使用的字节并通过 RTC 驱动验证和还原。Python 工具在这之前保存整段基线。清醒态端口验证和普通重启留存，分别回答两个不同的问题。 [Intel 600 系列 PCH 固定 I/O 解码](https://edc.intel.com/content/www/ru/ru/design/ipla/software-development-platforms/client/platforms/alder-lake-mobile-p/intel-600-series-chipset-family-on-package-platform-controller-hub-pch-datash/002/fixed-i-o-address-ranges/)

`0x78–0x7E` 记录随机轮次、CRC 和阶段。当前日用诊断配置里的 `-ngreennvshash` 和 `-ngreenwakemark` 使用其它 CMOS 字节。生成器会拒绝已知会争用记录或改变同轮睡眠行为的其他实验参数。新内核构建需重新核对指令和 CMOS 使用。

## 现场步骤

1. 在 x86-64 Ubuntu 上把 `wake_probe.py` 放到可写目录，武装普通重启对照。脚本需要 Python 3 和 `cc`（Ubuntu 的 `build-essential` 提供）。`arm` 自动在 `/tmp` 编译并运行内置的 RTC 校验，完成后清理临时文件。脚本和回执可以放在 FAT 分区，`read` 无需编译器。工具写 RTC 前先保存原始回执。请保留该回执。

   ```sh
   sudo python3 wake_probe.py arm --with-pm1 control.json
   ```

2. 保持当前 OpenCore 配置，普通重启后进入 Ubuntu，读取 `control.json`。期望新的 boot ID、`armed` 和 `pm1.state=absent`。恢复原始字节后再用不同文件名武装故障轮。若不满足，保留回执并排查 RTC 端口或留存。

   ```sh
   sudo python3 wake_probe.py read control.json --restore
   sudo python3 wake_probe.py arm --with-pm1 failure.json
   ```

3. 为故障轮准备一个可独立回退的实验引导入口。在双点候选副本中启用上述两个条目。核对启动的是目标构建，保存 OpenCore 补丁命中回执或独立的运行时字节核验。保留当前可启动的 OC 配置作回退。普通启动验收后只做一次 macOS 睡眠，记录是否在未按键前复位。回到 Ubuntu 后先读回本轮标记和 EC 原因码。

   ```sh
   sudo python3 wake_probe.py read failure.json
   ```

4. 保存结果后用 `sudo python3 wake_probe.py read failure.json --restore` 恢复本轮占用的九个字节，回退到原引导配置。若工具报告 `unknown`，先保存输出及 RTC 基线并核对回执归属，再按实际状态处理。

| 读回 | 后续修复方向 |
|---|---|
| `early-wake`，本轮 CRC 与轮次匹配 | XNU 到过固件恢复专用路径，已执行到 TSS 描述符写入之后、`LTR` 之前。优先追这一步往后的 CPU 上下文与 ACPI 唤醒交接。 |
| `armed`，补丁命中已确认，且有本轮新鲜的 PM1 请求标记与 EC `B1` | 优先追 SMM 最终提交和 EC 对 S3/S4 状态的判定。仍需考虑恢复早于插桩点失败或当时 RTC 写入不可用。 |
| `unknown`，或缺少补丁命中／留存资格 | 保存原始结果，先检查工具和轮次。 |

本候选已通过本机内核字节唯一性、替换指令反汇编、plist 语法、与原配置语义差异及轮次协议模拟检查。现有 OpenCore 1.0.7 校验器对原配置和候选均报相同的 14 项兼容性问题，实际 OpenCore 版本与补丁加载待实机验收。Linux C 辅助程序通过了使用模拟端口的编译、写后还原和别名不符测试，Ubuntu 原生编译和实际 RTC 端口仍待验证。
