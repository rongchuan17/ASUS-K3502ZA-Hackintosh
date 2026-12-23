# ASUS K3502ZA 睡眠双点采集

脚本记录 macOS 到达 PM1 端口写入前准备提交的值，以及随后是否到达 XNU 早期恢复路径。测试前在 Ubuntu 武装，故障后回 Ubuntu 读回。同一轮的两个结果都保存在 CMOS。BIOS SMM 内部两次读取不在本次采集范围内。

## 1. 找到目录并检查工具

进 x86-64 Ubuntu，接 AC，先运行：

```sh
lsblk -o NAME,SIZE,FSTYPE,LABEL,PARTUUID,MOUNTPOINTS
```

在文件管理器打开本机约 1 GB 的 FAT 分区，卷标为 `NO NAME`，进入新版目录 `early-wake-rtc-check-20261111`。在该目录打开终端，运行：

```sh
sha256sum -c SHA256SUMS.txt
command -v python3
command -v cc
```

两项文件校验应都为 `OK`。若 Ubuntu 缺少 `cc`，可安装 `build-essential`。执行 `arm` 时脚本会在 `/tmp` 自动编译和运行 RTC 校验程序。

先保存只读比对报告。它会输出内核读值和端口两次读值，不写 CMOS 数据。

```sh
sudo python3 wake_probe.py rtc-check > rtc-check.txt 2>&1
cat rtc-check.txt
```

只有报告同时显示 `reference_stable=1 alternate_stable=1 matches=1`，且 `distinct` 至少为 3，才继续下面的普通重启对照。否则带回 `rtc-check.txt`，保持 OpenCore 候选关闭。此前端口校验失败留下的旧 `control.json` 仅作回执保存。

## 2. 先做普通重启对照

使用当前普通启动配置。在 Ubuntu 的采集目录运行：

```sh
sudo python3 wake_probe.py arm --with-pm1 control.json
```

看到「已武装轮次」后，普通重启，再进 Ubuntu。回到同一目录读回：

```sh
sudo python3 wake_probe.py read control.json
```

结果应为 `state=armed`、`pm1.state=absent`，并且 `boot_id` 与 `control.json` 中武装时的值不同。符合时，恢复 CMOS 原始值并武装下一轮：

```sh
sudo python3 wake_probe.py read control.json --restore
sudo python3 wake_probe.py arm --with-pm1 failure.json
```

任一步报错时保留原始输出和回执。本工具会拒绝覆盖已有的 `.json`，下一轮可以换新文件名，后续读回与恢复也使用该文件名。

## 3. 做一次 macOS 故障采集

macOS 工作区的 `work/early-wake-20261111/config.pm1-wake.candidate.plist` 是双点候选。它适用于 macOS 26.7.1（25G241），两个条目默认关闭。准备可独立回退的实验引导入口，在实验配置中启用以下两个条目：

- `K3502ZA native PM1 outw marker (25G241)`
- `K3502ZA early XNU wake marker (25G241)`

保留当前可启动的 OC 配置。确认目标构建、两条补丁命中，以及普通启动能正常进桌面后，再做一次菜单睡眠。记录机器是否自行出现开机 Logo、是否需要按电源键才能开机。结果出来后尽快进入 Ubuntu，先读本轮标记。

## 4. 读回并恢复原始字节

回到 FAT 分区的同一目录运行：

```sh
sudo python3 wake_probe.py read failure.json > failure-result.txt && cat failure-result.txt
```

- `pm1.state=pre-outw` 会显示端口、位宽、原始值和 `slp_typ`。例如 `0x3401` 解码为 `5`（S3）。
- `state=early-wake` 表示已执行到 XNU 的早期恢复标记点。
- `state=armed` 表示未读到早期恢复标记。请同时保留两条补丁的命中回执。
- `unknown` 或 `pm1.state=partial` 时，先保存原始输出和回执，核对轮次后再处理。

保存结果后运行：

```sh
sudo python3 wake_probe.py read failure.json --restore
```

看到「原始 CMOS 字节已读回验证」后，实验引导配置可回退。请保留 `control.json`、`failure.json` 和 `failure-result.txt`。
