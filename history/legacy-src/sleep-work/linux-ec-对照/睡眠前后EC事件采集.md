# 睡眠前后 EC 事件采集（macOS + Linux，只读）

## macOS 侧（普通启动即可，不睡眠）

以下命令只读，无写入：

```bash
# 1. 当前启动后 EC 命令区基线
python3 -I /Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/src/probe/read_probe.py

# 2. EC 驱动匹配状态（是否走了 ECW 共享内存协议）
ioreg -c AppleACPIEC -l 2>/dev/null | head -100

# 3. EC SCI 中断次数（两次相减，看睡眠过程是否有 EC 事件）
# 进睡眠前跑一次：
ioreg -c AppleACPIEC -l 2>/dev/null | grep -iE 'query|interrupt|event' | head -10
```

再加一条睡眠专用验证：手动睡眠一次（授权另行确认；这里只是采集说明，
实际是否睡由用户决定）-> 失败重启后回来 -> 跑第 1 条 read_probe.py。

## Linux 侧（SystemRescue，root）

```bash
# 睡眠前：
cat /sys/kernel/debug/ec/ec0/io 2>/dev/null | head -64 > ec-before.txt
# 或 dmesg 抓 EC 驱动行：
dmesg | grep -i 'acpi.*ec\|embedded' | head -20

# deep S3：
echo deep > /sys/power/mem_sleep && echo mem > /sys/power/state

# 唤醒回来立刻：
cat /sys/kernel/debug/ec/ec0/io 2>/dev/null | head -64 > ec-after.txt
dmesg | grep -i 'acpi.*ec\|embedded\|_Q\|query' | tail -30 > ec-dmesg-after.txt
```

## 对比点
- Linux 睡后 EC 命令残留地址（上轮是 0x0C50，_QDC 事件地址）
- macOS 失败后命令残留（0x902D，电池读）
- macOS 是否缺少“写/应答类”命令（CMD1=0x81）
