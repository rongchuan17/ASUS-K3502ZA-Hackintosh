# 现场来源与范围

- 归档编号 230，新建于 2026-12-17，上海时间。工作基线见上级 00、01、01/验收的 v25 复盘和 v26 两阶段验收，以及 229 的构建清单。v26 的 18:06 验收优先于报告前半部分的待部署状态。
- 系统报告取 /Library/Logs/DiagnosticReports 下 Kernel_2026-12-1[567]-*.gpuRestart，原文件名和 SHA-256 在 reports.json。watchdog 取同位置 WindowServer_2026-12-17-213655_*.spin，仅保存相关符号化堆栈。该采样时间为 21:36:39.263 至 21:36:44.812。
- 内核统一日志原始窄窗口另存 kernel.log，extended.log 扩展至 21:38 并加入 WindowServer。统计只至 21:36:59.999，避免把重启后记录归入故障段。统一日志命令如下，保留记录可能随时间轮转。

```sh
/usr/bin/log show --start "2026-12-17 21:24:15" --end "2026-12-17 21:38:00" --style compact --info --predicate '(process == "kernel" OR process == "WindowServer") AND (eventMessage CONTAINS[c] "restart_channel" OR eventMessage CONTAINS[c] "checkGPUProgress" OR eventMessage CONTAINS[c] "waitForStamp" OR eventMessage CONTAINS[c] "GPURestart" OR eventMessage CONTAINS[c] "synchronize timed out" OR eventMessage CONTAINS[c] "eventTimeout" OR eventMessage CONTAINS[c] "GPU Reset")'
```

- 用户贴文记录为出处的重启前遥测，未当作原始二进制重读。CCS 提交从 1149 至 16006。wake-timeout-count 127，最后 31，677/662。stranded-null-timeouts、work-count 均 126，wait-count、wakes 均 0。empty-mask 和 repeated-mask 均 128，synthetic-retire-blocked 126，ccs-idlw 2。resets、rcs-reset-ok、sibreplays、sibrestores、pend-bankflip-skips、ccs-hws-result、rcs-idle-wait-timeouts 各 1，exfix 2，wa-reapplies 3，wa22011802037-idle-ok 0。标量可能早于最后一条日志。
- 查过 05 索引和“文稿”可读文件。时间检索 21:23–21:39 未命中文件，补查 20:00 以后及 stranded、gpu-reset-v1、ui-timeout-v1、ioreg 和 212427 等文件名，排除本次工作树。命中两份 Geekbench 7 CPU 1117612 同一结果，非 Metal 转储。访问受限的 262 条路径都在 07 的旧归档，不据此断言整盘绝无副本。159、183 的历史事故原始二进制成功解码。重启后 22:17 单次只读验证见 capture-smoke.log。
- IOAF 来自 SystemKernelExtensions.kc，SHA-256 c29d75fc8d22cfa880675fa181917d2159aefda336df665169977a259bea56c8。tools/extract.py 由 05 索引指向的 04/02/work/asus-bcs-handoff-20261030/extract-ioaf.py 改到 tmp，限本版本与反汇编。导出视图仅重定位必要偏移，非可装载镜像，dwarfdump 不能解析未调整的 LC_DYSYMTAB。tools/native.py 直接读取 LC_UUID，和采样加载 UUID 双向核对。TGL 取 /Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics，和 01 留档哈希相同。
