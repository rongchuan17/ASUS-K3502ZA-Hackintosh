# 只读 CMOS/RTC 闹钟观测候选（v3.4，未安装）

2026-11-06。离线构建完成；尚未写入 EFI，未重启，未睡眠，未改 pmset。
目标：在**不睡眠**的情况下确认 `pmset schedule wake` 是否真的把闹钟写进
CMOS（Status B AIE + 秒/分/时/日闹钟寄存器），从而判断“S3 内闹钟不醒”
是 RTC 没武装，还是武装了但唤醒路径失败。

## 构建身份

| 项 | 值 |
|---|---|
| kext | `cmos-candidate/ASUSResetProbe.kext` |
| UUID | `44A781DD-BC2F-3A98-B79E-035FFEE60648` |
| SHA256（Mach-O） | `ce393ff734dc416bc83ad010645ff25bea34b94e32788b4c90b9dd5aafb47fe0` |
| 签名 | codesign `--verify --strict` 通过 |
| 源码 | `src/probe/ASUSResetProbe.cpp` |
| 构建日志 | `cmos-candidate/build-log.json` |

只新增了两件事：

1. `-asuswakearmcmos` 门控：在启动后 5 秒和 180 秒各做一次 CMOS 只读快照；
2. 复用已有 `-asuswakearmawake`：5 秒时读 PM1a_STS/EN 与 GPE0_EN，
   用于验证端口布局（awake 值，不是 S3 终点值）。

没有新增任何写操作、睡眠通知、定时唤醒或电源动作。

## 读什么、不读什么

通过 `outb(0x70, index); inb(0x71)` 读取：

- 0x00–0x09：当前秒/分/时/日/月/年（BCD）；
- 0x0A Status A（UIP 位，用于等待更新结束）；
- 0x0B Status B（bit5 AIE，bit6 PIE，bit7 SET）；
- 0x0D：FADT `DayAlarm=0x0D`，即日闹钟寄存器；
- 0x01/0x03/0x05：秒/分/时闹钟。

**不读 0x0C Status C**：读它会清除 RTC 闹钟标志，破坏证据。
**不写任何 CMOS/RTC 数据字节**；0x70 只做索引选择。这是与 `AppleRTC::rtcDump`
同类的只读访问，但仍会与 AppleRTC 竞争，故读两次并要求完全一致，
不一致时发布 `read-mismatch` 而不是猜测值。

## 安装步骤（需单独同意）

1. 备份当前 EFI 的 `ASUSResetProbe.kext` 与 `config.plist`（工作区 + OC 盘各一份）。
2. 用 `cmos-candidate/ASUSResetProbe.kext` 替换
   `/Volumes/OC/EFI/OC/Kexts/ASUSResetProbe.kext`。
3. 在 `boot-args` 保留 `-asusresetprobe`，追加
   `-asuswakearmcmos -asuswakearmawake`（布尔参数带横杠）。
4. `plutil -lint` / plist 校验，记录修改前后 SHA256。
5. 用户手动普通重启一次；不睡眠。

## 观测步骤（普通启动后，无睡眠）

1. 启动后 ~10 秒，记录当前时间并安排一个 10 分钟后的唤醒（只登记，
   不睡眠）：
   ```bash
   date
   sudo pmset schedule wake "$(date -v+10M '+%m/%d/%y %H:%M:%S')"
   sudo pmset -g sched
   ```
2. 等到启动后 ~65 秒（探针第二次快照已发布），读取：
   ```bash
   ioreg -l -p IOService | grep -E 'asus-wake-arm-cmos|asus-wake-arm-awake'
   python3 -I src/probe/read_probe.py --out /tmp/probe-cmos
   ```
   关键字段：
   - `asus-wake-arm-cmos-5s-aie` / `180s-aie`
   - `asus-wake-arm-cmos-65s-alarm`（BCD：秒|分<<8|时<<16|日<<24）
   - `asus-wake-arm-cmos-65s-statusb`
   - `asus-wake-arm-cmos-65s-status`（valid / read-mismatch / uip-timeout）
3. 取消这次登记（不触发电源动作）：
   ```bash
   sudo pmset schedule cancelall
   ```
4. 保存 `ioreg` 输出与 `/tmp/probe-cmos/manifest-*.json`。

## 判定

| 180s 快照 | 解释 | 下一步 |
|---|---|---|
| `status=valid`，`aie=1`，`alarm` 与 10 分钟后时刻的 BCD 匹配 | `pmset` 已把闹钟写进 CMOS | 问题在 `RTC_EN`/S3 唤醒路由；做睡前 PM1_EN 终点观测或短窗口唤醒实验 |
| `status=valid`，`aie=0` | `pmset` 没有把闹钟写进硬件（或随后被清除） | 先修/替代 RTC 闹钟编程路径；30 秒睡眠实验无意义 |
| `status=read-mismatch` 或 `uip-timeout` | 读取与 AppleRTC 竞争，不能下结论 | 重试一次；仍失败则改用 AppleRTC 内部接口或放弃该通道 |

## 回退

1. 删除 boot-args 中的 `-asuswakearmcmos -asuswakearmawake`。
2. 恢复备份的 `ASUSResetProbe.kext` 与 `config.plist`。
3. plist 校验；下次启动核对探针 UUID 与 `asus-reset-probe` 属性。

## 边界

- 本候选只读，不证明 S3 终点 `RTC_EN`；awake 的 PM1_EN 不能代替 S3 终点。
- 不读 Status C，不写 RTC，不安排睡眠，不触发唤醒。
- 若 180s 快照显示 AIE=1，仍不能证明 `pmset schedule wake` 会在 S3 前保留；
  它只证明“登记后、清醒时”硬件已武装。
