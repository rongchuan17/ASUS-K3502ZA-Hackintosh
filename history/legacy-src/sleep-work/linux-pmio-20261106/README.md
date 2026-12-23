# Linux 睡前 PMIO/EC 写序列对照（2026-11-06）

目的：在 Linux 成功 deep S3 上抓“睡前最后写入”的寄存器/EC 字段，与 macOS
的静态 `_PTS`/LPTS 和动态行为对比，找 macOS 缺失或写错的 EC 睡眠状态转换。

## 抓什么

`asus-ec-trace.sh --deep-sleep --pmio` 会：

- 用 kprobe 抓 `acpi_os_write_port`：端口 0x1800–0x187F
  （PM1_STS/EN/CNT、PM1_TMR、SMI_EN/STS、GPE0、Intel OC WDT 0x1854）；
- 抓 `acpi_ex_system_memory_space_handler` 对 ECW 窗口 0xFE0D0000–0xFE0FFFFF
  的写请求；
- 用 dynamic debug 抓 EC 端口 0x62/0x66 的 CMD/DATA 读写；
- 睡前/睡后各做一次 EC io 256 字节镜像；
- 记录 suspend/resume、dmesg、boot_id、suspend_stats。

不改 EC、不写 RTC、不装新驱动；只读 + 一次 deep S3。

## 运行

在 ASUS 的 Linux（此前成功 deep S3 的那个系统）上：

```bash
sudo mkdir -p /mnt/oc
sudo mount -t vfat /dev/disk/by-partuuid/44850de5-5a93-43b2-aac9-c455af6047e4 /mnt/oc
sudo bash /mnt/oc/ASUS-EC-PMIO-20261106/run.sh
```

按提示输入 `YES`。脚本会在 5 秒后进入 deep S3；约 30 秒后用你此前成功
唤醒的方式（电源键）唤醒。结果 `.tar.gz` 写在同目录
`ASUS-EC-PMIO-20261106/asus-ec-trace-*-deep-sleep.tar.gz`。

回到 macOS 后，OC 分区会以 `/Volumes/OC` 出现（如未自动挂载，
`diskutil mount disk2s4`），可直接读取结果。

## 判读重点

1. Linux 在 S3 前是否写 0x1830 `SMI_EN` / 0x1834 `SMI_STS`？
2. 是否写 0x1854 WDT（EN/TOV）？
3. PM1_EN（0x1802）最终 RTC_EN/PWRBTN_EN 位是什么？
4. GPE0_EN（0x1870–0x187F）最终掩码是什么？
5. EC 端口/ECW 在 S3 前是否有任何写？地址和值是什么？
6. 睡后 EC io 的 0xE9/CD58 等字段如何变化？

这些是“Linux 成功路径”的终点快照；与 macOS 的睡前行为对比后，再决定
是否需要补一个具名写入。禁止在语义未确认前盲写 EC。

## 边界

- 本包只用于 Linux 侧对照；不修改 macOS EFI/驱动。
- Linux 睡眠由你手动确认后执行；助手不执行睡眠/重启。
- 若 Linux 侧本轮 S3 失败或未返回，停止并保存结果，不重复。

## 单文件版本（推荐）

`asus-pmio-sleep.sh` 是自包含版本：固定 `deep-sleep + --pmio`，运行前提示输入
`YES`，所有结果（目录与 `.tar.gz`）都写在**脚本同一级目录**，不需要 `run.sh`。

```bash
sudo bash /mnt/oc/ASUS-EC-PMIO-20261106/asus-pmio-sleep.sh
```

输出：

```
/mnt/oc/ASUS-EC-PMIO-20261106/asus-ec-trace-<UTC>-deep-sleep/
/mnt/oc/ASUS-EC-PMIO-20261106/asus-ec-trace-<UTC>-deep-sleep.tar.gz
```

## 2026-11-06 一次性扩展采集

单文件脚本已加入以下只读快照/探针，尽量一次拿全：

- `/proc/acpi/wakeup`：Linux 的 ACPI wake 设备表（与 macOS acpi-wake-gpe 对照）；
- `/sys/kernel/debug/wakeup_sources`、`/proc/interrupts`；
- `/dev/port` 读 0x1800–0x187F：PM1_STS/EN/CNT/TMR、SMI_EN/STS、GPE0、WDT 原始字节；
- `/dev/mem` 读 0xFE0D0000 起 192KiB：与 macOS 探针同一 ECW 窗口；
- `lspci -vv` 与每个 PCI 设备的 `power_state`；
- `acpi_os_read_port` / `acpi_os_write_port` 探针（0x1800–0x187F）；
- SMI_EN/SMI_STS/WDT 写请求的内核栈（`$stack`，best-effort）；
- `acpi_evaluate_object` 方法名与 `acpi_enter_sleep_state` 的 S 状态（best-effort）；
- EC 动态调试 additionally 包含 query/transaction/suspend/resume；
- tracefs `available_events`/`available_filter_functions` 清单，便于判断探针是否可用。

所有新增项都是只读；`/dev/port` 的 0x70/0x71 没有使用，避免触碰 RTC 索引。

## POST 端口 0x80 读回试验

在同机 Ubuntu 上运行下面的命令，输入 `YES` 后按以往方式唤醒一次。挂载路径不同的话，替换命令中的 `/mnt/oc`。

```bash
sudo bash /mnt/oc/ASUS-EC-PMIO-20261106/asus-pmio-sleep.sh --post80
```

脚本在基线、请求睡眠前、恢复后首次回到用户态、约 3 秒后各读一次 `0x80`。读数保存到结果目录和压缩包里的 `post80.txt`，同时打印到终端。基线或睡前读取失败时会在进入睡眠前停止。若基线读不到，查看 `post80-read.log`（存在时）和 `post80.txt`。

BIOS 的 S3 回调对 `0x80` 执行 16 位写 `0xB503`。脚本通过 `/dev/port` 进行 8 位读，能对照低字节 `0x03`。如果恢复后新出现 `0x03`，可以在第二次 Linux deep S3 中验证是否重复出现。读数固定或为 `0xFF` 时，这个试验无法判断 S3 回调是否执行。端口由 PCH 路由到 eSPI 或 PCIe，读回值取决于接收端及其留存行为。 [BIOS 逆向记录](../bios-re-20261108/S3-根因-S4S5机制.md) · [Intel 固定 I/O 端口表](https://edc.intel.com/content/www/us/en/design/ipla/software-development-platforms/client/platforms/alder-lake-mobile-p/intel-600-series-chipset-family-on-package-platform-controller-hub-pch-datash/002/fixed-i-o-address-ranges/) · [Linux `/dev/port` 读实现](https://github.com/torvalds/linux/blob/master/drivers/char/mem.c)
