# Linux `acpi_sleep=nonvs` 单变量对照方案（已执行：阴性）

- 日期：2026-11-07
- 目的：验证“macOS 可能缺少 ACPI NVS 保存/恢复”这条从未验证的线索
- 风险：不触碰 macOS、不改 EFI；只启动 Linux USB 并做一次 S3
- 现状：Linux 同机 deep S3 已成功多次（11-04、11-05、11-06）；macOS 侧从未成功

## 0. 结果（2026-11-07）

**阴性：`acpi_sleep=nonvs` 下 Linux 仍可正常唤醒。**

- 用户报告：“nonvs 可以醒过来”；
- 待补证据：`/sys/power/mem_sleep` 是否切到 `deep`、`dmesg` 是否出现
  `PM: suspend entry (deep)`、boot_id 是否不变、`suspend_stats.success` 是否 +1；
- 若证据确认是 deep，则 **ACPI NVS 缺失假设排除**，不再投入。

---

## 1. 背景

- Linux 成功进入 deep S3 时，内核会保存/恢复约 **1.1 MiB ACPI NVS** 内存；
- 11-05 的离线审计提出：macOS `AppleACPIPlatformExpert::sleepPlatform` 反汇编中
  **没有看到显式的 ACPI NVS 复制**；
- 如果这个差异是根因，那么让 Linux **不保存/不恢复 NVS**（`acpi_sleep=nonvs`），
  Linux 也应该出现类似 macOS 的 S3 失败；
- 该实验零 macOS 风险，信息量高。

---

## 2. 环境

| 项 | 值 |
|---|---|
| 介质 | SystemRescue USB，卷标 `RESCUE1302` |
| 已记录的启动 cmdline | `BOOT_IMAGE=/sysresccd/boot/x86_64/vmlinuz archisobasedir=sysresccd archisolabel=RESCUE1302 iomem=relaxed copytoram checksum` |
| 已知成功样本 | `work/linux-pmio-20261106/results/asus-ec-trace-20261106-121437Z---deep-sleep/` |
| 采集脚本 | `work/linux-pmio-20261106/asus-pmio-sleep.sh`（单文件，输出到脚本所在目录） |

---

## 3. 操作步骤

### 3.1 启动并加入参数

1. 插 RESCUE1302，开机选 USB。
2. 在 SystemRescue 启动菜单上，选中默认项后按 **Tab**（或 **e**）编辑内核行。
3. 在行尾追加一个参数：

```
acpi_sleep=nonvs
```

4. 回车启动。
5. 进入系统后先确认参数已生效：

```bash
cat /proc/cmdline | tr ' ' '\n' | grep -x acpi_sleep=nonvs
```

必须输出 `acpi_sleep=nonvs`，否则本轮无效，不要继续。

### 3.2 准备 deep S3

```bash
cat /sys/power/mem_sleep          # 期望 [s2idle] deep
echo deep > /sys/power/mem_sleep
cat /sys/power/mem_sleep          # 期望 s2idle [deep]

cat /proc/sys/kernel/random/boot_id
cat /sys/power/suspend_stats/success
```

### 3.3 执行一次 S3

```bash
# 记录起点
cat /proc/sys/kernel/random/boot_id | tee /tmp/nvs-boot-before.txt
date +%s | tee /tmp/nvs-t-before.txt

# 进入 S3
systemctl suspend
```

- 等 **30–60 秒**；
- 按一次电源键唤醒。

### 3.4 醒来后采集

```bash
date +%s | tee /tmp/nvs-t-after.txt
cat /proc/sys/kernel/random/boot_id | tee /tmp/nvs-boot-after.txt
cat /sys/power/suspend_stats/success
dmesg | grep -iE "PM: suspend entry|PM: suspend exit|ACPI: EC: EC stopped|ACPI: EC: EC started|Low-level resume|ACPI: Waking up" | tail -20
```

### 3.5 可选：完整采集

```bash
cd /path/to/asus-pmio-sleep.sh
sudo bash ./asus-pmio-sleep.sh
```

（脚本会把结果写到脚本所在目录；不要覆盖已有 results。）

---

## 4. 判定

| 结果 | 结论 |
|---|---|
| boot_id 不变、`suspend_stats.success` +1、dmesg 有 `Low-level resume complete` | **nonvs 不影响 Linux S3** → 排除“ACPI NVS 缺失”这条 |
| boot_id 改变 / 复位 / 无法唤醒 / dmesg 停在 `PM: suspend entry` 之后 | **nonvs 让 Linux 也失败** → 强证据指向 macOS 缺少 ACPI NVS 保存/恢复，应转向 `AppleACPIPlatform` 的 NVS 处理 |

注意：

- 这是**单变量**：本轮只加 `acpi_sleep=nonvs`，不要同时改 `mem_sleep`、内核版本、显示参数；
- 建议先做一次**不加参数**的 deep S3 作为同轮对照（已知可成功，确认介质/机器状态正常），再做 nonvs 轮；
- 如果 nonvs 轮失败，保存 `/tmp/nvs-*` 和 dmesg，重启回 macOS 后再分析。

---

## 5. 回退

- 不写磁盘、不改配置；重启即恢复。
- 只要不在 Linux 里执行安装/分区操作，对 macOS 无影响。

---

## 6. 结果记录

建议把本轮输出保存到：

```
work/audit-20261107/linux-nvs-<日期>-<时间>/
  cmdline.txt
  boot-before.txt
  boot-after.txt
  suspend-stats.txt
  dmesg-tail.txt
  conclusion.md
```

并在 `conclusion.md` 里写：是否 nonvs、boot_id 是否变化、suspend_stats、判定。
