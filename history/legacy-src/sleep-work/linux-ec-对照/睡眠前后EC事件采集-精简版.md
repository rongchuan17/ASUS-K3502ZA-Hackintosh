# 两端观测步骤（只读，2026-11-05）

## macOS 侧（醒着做，不睡眠）

以下命令只读：

```bash
# A. 睡眠日志中的 EC 错误（上一次及历史）
log show --last 1d --predicate 'subsystem == "com.apple.iokit.IOACPIFamily" OR senderImagePath CONTAINS "AppleACPIEC"' --info --debug 2>/dev/null | grep -iE 'EC|query|_Q|SCI|timeout|fail' | tail -30
```

如果 A 没有输出，尝试看谁在读 EC（电池驱动一直在跑，说明读路径通）：

```bash
ioreg -c AppleSmartBatteryManager -l | head -30
pmset -g batt
```

## Linux 侧（root）

```bash
# B. deep 睡眠前后抓 EC io 镜像（需 debugfs 的 ec 模块）
modprobe ec_sys write_support=0 2>/dev/null
od -A x -t x1 /sys/kernel/debug/ec/ec0/io > ec-before.txt

# C. 睡一次 deep S3：
echo deep > /sys/power/mem_sleep && echo mem > /sys/power/state

# D. 唤醒回来立刻：
od -A x -t x1 /sys/kernel/debug/ec/ec0/io > ec-after.txt
dmesg | grep -iE 'acpi.*ec|_Q|query|SCI' | tail -30 > ec-events-after.txt
```

## 要找的对比点

| 对比 | 预期 |
|---|---|
| Linux 睡前 vs 睡后的 EC io dump | 找出成功睡时 EC 写过的地址 |
| macOS 的 EC io/电池路径 + 失败后 ECW2 残留 | macOS 睡眠是否也写了同一些地址 |
| macOS log 里 EC _Q 事件（特别是 _QDC/0x0C50 相关） | 是否超时或缺席 |

把 B/D 的四个文件 + A 的输出发回，判读再由 Claude 做。
