# fECSupportsDeepSleep 验证 — OpenCore Kernel Patch 配置（2026-11-08）

> 目标：在 kext 加载**之前**把 `AppleACPIPlatformExpert::smcReadyNotifierHandler`
> 里的 `cmp Generation, 3` 改成 `cmp Generation, 1`，使 SMCGeneration=2 也置位
> `fECSupportsDeepSleep=1`，走 deep EC 睡眠路径。之前 NootedGreen 补丁太晚（平台
> kext 先于 GPU kext 加载，SMC ready 回调早已执行完），所以这次用 OpenCore 在启动早期打。

## 1. 补丁点（已反汇编核实，唯一）

```
__ZN23AppleACPIPlatformExpert23smcReadyNotifierHandlerEPvP9IOServiceP10IONotifier:
  ...
  +0xA4  cmpl $0x3, %eax           83 f8 03   ← Generation >= 3 才置位
         jb   +0x54                 72 54
         movb $0x1, 0x1dc(%r14)     41 c6 86 dc 01 00 00 01   ← fECSupportsDeepSleep=1
```
`0x1dc(%r14)` 全 KC 仅此一处（已核对），字节模式唯一。

## 2. OpenCore `Kernel > Patch` 条目

```xml
<dict>
    <key>Base</key><string></string>
    <key>Comment</key><string>fECSupportsDeepSleep: Generation&gt;=3 -&gt; &gt;=1</string>
    <key>Count</key><integer>1</integer>
    <key>Enabled</key><true/>
    <key>Find</key><data>g/gDclRBxobcAQAAAQ==</data>
    <key>Identifier</key><string>com.apple.driver.AppleACPIPlatform</string>
    <key>Limit</key><integer>0</integer>
    <key>Mask</key><data></data>
    <key>MaxKernel</key><string></string>
    <key>MinKernel</key><string></string>
    <key>Replace</key><data>g/gBclRBxobcAQAAAQ==</data>
    <key>ReplaceMask</key><data></data>
    <key>Skip</key><integer>0</integer>
</dict>
```

- Find 十六进制：`83 f8 03 72 54 41 c6 86 dc 01 00 00 01`
- Replace 十六进制：`83 f8 01 72 54 41 c6 86 dc 01 00 00 01`
- 只改 `03 → 01` 一个字节（`cmp eax,3` → `cmp eax,1`），其余 12 字节不变。

## 3. 应用方式

在 `config.plist` 的 `Kernel > Patch` 数组里**追加**上面这个 `<dict>`（用
ProperTree / plist 编辑器，或脚本追加）。改完 `plutil -lint` 校验、备份原 config。

> 注意：如果 OpenCore 报「未命中」（启动时日志有 "patch not found"），说明
> `Identifier` 或字节模式对不上，先停下来把 OpenCore 日志发回来，不要继续睡眠。

## 4. 验证流程（严格单变量）

1. 装 PMIO 捕获版 sleepcap（`install-sleepcap3.sh`，UUID `C561A994…`），
   普通重启 → 点睡眠 → 解码，记录 **shallow 基线**的 PM1_EN/GPE0_EN。
   （预期 PM1_EN=0x0420、GPE0_EN=0x00A200，与历史 ptsmark 一致，作为同构建基线。）
2. 加 OpenCore 补丁条目，普通重启 → 点睡眠 → 解码，对比 PM1_EN/GPE0_EN：
   - **变了** → 补丁生效（fECSupportsDeepSleep 真的置 1 了），再看睡眠是否修复；
   - **没变** → 补丁没命中/没生效，不算负结果，回来调 Identifier/字节模式。

## 5. 判定

| PM1_EN/GPE0_EN | 睡眠 | 结论 |
|---|---|---|
| 变 | 修复 | fECSupportsDeepSleep=0 即根因 |
| 变 | 仍复位 | fECSupportsDeepSleep 非根因（补丁已确认生效，方向干净排除）|
| 不变 | 仍复位 | 补丁未生效，继续调 OpenCore 配置 |

## 6. 回退

- 删掉该 Patch 条目（或 `Enabled=false`）即回退，不写磁盘 kext、不改 AppleACPIPlatform。
- 若打补丁后启动异常：进 OpenCore 选择器用 UEFI Shell 改回 config，或用 Windows/Linux
  挂载 OC 分区删除该条目。
