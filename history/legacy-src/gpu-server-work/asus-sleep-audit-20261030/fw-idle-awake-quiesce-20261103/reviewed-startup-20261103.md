独立复核：本轮普通启动软件核验通过。

当前启动 CBB85D6B-C8F8-44B0-BDF8-31B5F7D54364 在 Sleep Count=0 时，optional FW idle watchdog 已 phase=3 / Paused，inBody=0，493 次派发全部完成，493 次 rearm 在两次采样中均冻结，errors=0。关闭发生在开始后 60.000050807 秒。源码关闭流程包含 ONCE admission close 与完整 cancel_wait，后续 start 无法重新开启。

这只证明该可选 watchdog 的软件退出，不证明 GPU 已断电或其他 MMIO 已停止。直接 LRCA 条件修复仍未触发。

下一步可在保存本证据、完整回退磁盘 EFI 并核验 305 文件、再次取得同一启动的睡眠前关闭见证后，安排单次用户手动完整睡眠。无需为此额外重启；重启会退出本轮 RAM 候选。醒来后必须用 Sleep Count 和电源日志区分真实睡眠与仅熄屏/Doze。

失败只能排除该 optional watchdog 持续执行是本次复位的必要条件；成功一次也不能直接定为最终修复。
