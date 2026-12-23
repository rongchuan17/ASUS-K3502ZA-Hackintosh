# 方案 B：早退回桌面后立刻抓内核 PM 超时日志

原理：睡眠流程卡住时（历史 8~15 秒按键可回桌面），内核 ring buffer
里可能已写入 "PM notification timeout (service: %s, client: %s)"，
直接指出卡住的驱动名。自动重启会清掉 ring buffer，所以要在
早退回桌面的窗口内采集。

## 步骤（用户执行，需要 sudo 密码一次）

1. 菜单 → 睡眠
2. 黑屏后心里默数约 10 秒，按内置键盘（历史行为：红屏一闪回桌面）
3. 回到桌面后【立刻】在终端运行：

```bash
sudo dmesg | grep -iE 'PM .*timeout|notification timeout' | tail -20
```

4. 把输出（哪怕为空）发回。若空，再跑一条广撒网的：

```bash
sudo dmesg | tail -80
```

5. 同时把 pmset -g log 里最新一轮 Sleep 段落发回：
   pmset -g log | grep -B2 -A8 "$(date '+%Y-%m-%d %H')" | tail -30

## 判读

- 有 "PM notification timeout (service: X)" → 卡住的驱动 X 直接点名
- 全空 → 内核尚未超时（早退太快），下一轮改为睡眠后等 35 秒再按键回，
  让第一轮 30 秒超时日志先落盘
