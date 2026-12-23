# ASUS RAM 留存资格候选 v1

2026-11-01，Asia/Shanghai。**尚未实机执行，尚未证明跨复位留存，尚未修复睡眠。** 本候选只回答“能否在正常重启后安全认领并读回一页已知内容”。不接入睡眠探针或 NootedGreen，不修改任何已有 EFI 配置/驱动、RTC/NVRAM 或 pmset。所有安装/重启说明均为待授权的手动步骤，不是后台任务。

## 两个工具及实际扰动

- AsusJournalSeed.efi 是 **UEFI boot-service driver（subsystem 11）**，须用 Shell 的 `load -nc` 手动载入。它从当时空闲 RAM 的较大区间中选一页，限制在 16MiB..4GiB，通过 AllocateAddress 正式分配 4KiB ACPI NVS，检查归属后写入本 case 的已知模式并执行 CLFLUSH/MFENCE。随后发布一条独有的临时配置表、保存并回读核验 64-byte 描述文件。
- 它驻留到正常启动交接/重启；退出应用后留下无人持有资源的实现没有采用。UEFI 阶段还占用驱动映像及缓冲区（约 150KiB），会改变内存布局。进入 OS 后 NVS 页应继续保留，但仍需实机资格确认。没有睡眠回调或晚期等待。
- AsusJournalRead.efi 是 **UEFI application（subsystem 10）**。同一 UEFI 会话仍有 seed 的配置表时直接拒绝。它将描述文件视为不可信输入：检查 case、长度、版本、范围、对齐、已知模式 CRC 和提交字；仅当当前地图显示目标整页属于单一空闲 conventional RAM、属性合格时，才用 AllocateAddress 将其认领为自己的 LoaderData，再检查一次地图。全部通过后才有物理读取，读后尝试释放本次认领页，再保存报告。
- 旧页仍属 NVS/其他固件用途、被重用、映射不合格或认领失败时，均不读取旧地址。不会扫描邻近地址、RTC 或 MMIO。UEFI 分配操作本身可能清除原内容；读回不匹配无法区分固件清除、分配器清除或其他留存失败。

这些所有权规则依据 [UEFI 2.11 Boot Services](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html)：执行映像只能使用已分配给自己的内存；成功返回的 boot-service driver 可以驻留，普通应用需清理资源。NVS 类型的规定不等于故障复位保留保证。本工具的特定地址 NVS 分配是面向本 ASUS 资格测试的实现选择，不作为通用固件驱动发布。

## 固定单次身份和输出

case：`956e9aa8-a121-4d58-a6f2-bafacd484279`，这是 UEFI 资格轮身份，**不是 macOS boot UUID**。

输出保存在这两个工具所在卷的根目录：

- `ASUS-JQ-956e9aa8a121-SEED.bin`：64 bytes。
- `ASUS-JQ-956e9aa8a121-READ.bin`：4264 bytes，含明确停止原因、分配/释放状态及仅在安全读取后才填写的页面内容。

已有文件一律拒绝覆盖。保留旧 RTC/CAP-FAILURE 输出，不运行其脚本，不删除任何历史材料。本包不含自动运行脚本、启动项或 config.plist 变更。

## 待批准的普通重启资格步骤

仅在用户同意复制候选及这轮普通重启后执行；**不做睡眠**。

1. 将整个候选目录复制到按分区 UUID 确认的 UMaster，保持已有 EFI 不变。安装前再次核验候选清单、目标不存在和 EFI 基线哈希。
2. 用户手动正常重启，选择原有 UEFI Shell。按卷标签及目录内容识别 UMaster 的 fsN:，不能假定一直为 fs0:。进入候选目录后手动执行 `load -nc AsusJournalSeed.efi`。
3. 只有看到 **SEED READY** 且描述文件已成功保存才继续。Shell 显示“驱动加载成功”不代表资格成功：文件写入失败时驱动为维持资源所有权仍会驻留，但会明确打印 STOP。遇到任何 STOP 就结束本轮，不进入后续资格流程。
4. 退出 Shell，经原 UMaster 启动 macOS。只读保存本次 boot UUID、基线驱动 UUID/六标记及必要的日常功能确认。若普通启动异常，停止，不添加睡眠。此前的 seed 会在后续正常重启时清除驻留状态。
5. 用户再次手动正常重启，直接选 UEFI Shell，手动执行候选目录的 `AsusJournalRead.efi`。不要先启动 Windows 或再启动 macOS。保存 READ 输出；STOP、认领失败、内容不匹配都结束该 RAM 路线，不在同 case 上重试。
6. 返回 macOS 后仅复制这两个新文件归档，用 `python3 decode_result.py /复制路径/ASUS-JQ-956e9aa8a121-READ.bin` 解码，并核对用户确认的“seed→macOS→正常重启→reader”顺序。字节解码器不会自行宣布这条人工路线成立。

这需要用户手动完成两次普通重启。工具不调用 ResetSystem，不安排唤醒，不执行睡眠、关屏或注销。普通重启匹配只取得有限的通道资格；下一阶段仍要解决内核页映射、写入排序、完整探针边界，并另行准备睡眠候选。故障复位时 armed 也丢失属于通道失败，不能解释为某函数未执行。

## 停止与回退

不载入这两个工具即可继续使用原基线。候选仅新增一个目录和两个专属证据文件，没有改启动配置。若在 seed 的同一 UEFI 会话需要撤回，只能对 `load` 明确显示的本工具句柄使用 `unload`；卸载函数先移除自身配置表，再释放自身页。无法确定句柄时不要猜测。卸载失败就停止，由之后经同意的正常重启清除状态。

已进入 OS 后不热卸载；下一次正常重启清除其驻留状态。归档结果后可删除本候选目录及这两个专属输出。不要覆盖/恢复无关 EFI 文件。完整本地 EFI 快照和差异清单由 export-manifest.json 指向，供核对使用。

## 离线验证范围

共享访问门槛的主机故障检查、实际 reader 入口的文件/同会话拒绝检查、实际 seed 入口/卸载生命周期检查使用 ASan/UBSan，遇到异常立即失败。Python 解码器另测试跨语言格式、逐字节截断/损坏及自相矛盾的成功报告。PE 审查核对 subtype、重定位、入口、导入表和指令。

这些检查没有运行 UEFI 固件，没有证明本机 AllocateAddress 不清内存，也没有证明普通重启或故障复位保留。测试生成的 `/private/tmp/asus-qual-mock-only.bin` 是主机替身文件，不放进候选包，不得当作实机证据。

源码在 src/（工作目录中则为本目录）。重编需已有 Zig 0.15.2，可设置 `ASUS_ZIG=/绝对路径/zig sh build.sh`。case.json 已固定，重编不能随意换身份后复用旧输出。
