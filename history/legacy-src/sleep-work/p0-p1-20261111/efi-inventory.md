# efi-inventory — 实际引导 EFI 判定(2026-11-11,完成)

## 1. 结论

**本次实际引导 EFI = U 盘 `disk4s4`(卷标 OC,GPT 分区 UUID `44850DE5-5A93-43B2-AAC9-C455AF6047E4`,FAT,199.2 MB)。**

判定证据链(四个独立读数全部吻合):

| 读数 | 值 | 与谁吻合 |
|---|---|---|
| 运行中加载 NootedGreen UUID | `2CF51524-B4B7-36F2-87D3-7B5E99C7AD75`(基线) | disk4s4 盘上 kext 同 UUID、SHA `3180915c…` |
| NVRAM boot-args | 带 `-ngreenwakemark -ngreennvshash` | disk4s4 盘上 plist 同值 |
| /chosen boot-args | 与 NVRAM 一致 | 同上 |
| 工作区历史回执 plist | SHA `4b1af9b8…` | disk4s4 盘上 plist SHA **字节级一致** |

- 盘上 kext 二进制 mtime = `2026-11-10 02:56:32`,正是 02:56 回退脚本的运行时刻 → 该脚本**只写到了 kext(基线)、未动 plist**(plist mtime 停在 02:01,无 after 文件、无回执)。当前盘面状态 = 基线 kext + 实验态 plist,与本次运行状态完全一致。
- `Misc/Debug/Target=3`(屏幕日志)→ 三个候选 ESP 上都没有 `opencore-*.txt`,属预期,不构成矛盾。
- 该 U 盘设备号跨启动变化(11-10 历史文档 `disk2s4`/`disk3s4`,今日 `disk4s4`)。任何写操作前必须以**卷标 OC + GPT UUID `44850DE5…`** 重新确认身份。

## 2. 候选盘清单(2026-11-11 只读采集)

| 设备 | 卷标 | 内容 | 与本次引导的关系 |
|---|---|---|---|
| **disk4s4(USB)** | **OC** | **实际引导 OC**:config.plist `4b1af9b8…`、NootedGreen 基线、完整 bak 链 | ✅ 本次引导源 |
| disk4s1/4s3/4s5/4s6(USB) | EFI/PE/Install Macos/NO NAME | 安装介质/PE | 无关 |
| disk0s1 | ESP_EFI | EFI 目录(9-28)+ EFI.7z,无 EFI/OC | ❌ 非引导源 |
| disk0s6 | NO NAME | EFI 目录(11-07),无 EFI/OC | ❌ 非引导源 |
| disk0s9 | NO NAME | 10-30 旧 OC:plist `32664815…`、kext `FDC78ED0…`、Target=3 | ❌ 旧回退候选 |
| disk0s2 /Volumes/Untitled | Untitled(NTFS) | 10-23 更旧 OC:plist `696f7986…`,无 NootedGreen | ❌ 更旧回退候选 |
| disk0s4 | Untitled 1(NTFS) | Windows 数据盘,无 EFI | 无关 |
| disk0s5 /Volumes/NO NAME | NO NAME(FAT) | 诊断文件(bert/pmc/操作说明) | 诊断盘,与引导分开 |
| disk0s8 | APFS | 系统盘(boot-device-path 分区号 8 + UUID `F80829B0…` 双确认) | ✅ macOS 系统卷 |

## 3. 对 P0 的影响

- **日用基线恢复的写入目标 = disk4s4(USB OC 分区)**,不是内部三个 ESP。
- 内部 disk0s9(10-30 版)只能当丢失 U 盘时的旧回退,不能当恢复目标(kext 版本老、无 ubuntu 引导项、无 EC probe 补丁)。
- 回退材料:盘上自带完整 bak 链(config.plist.bak-*、NootedGreen.kext.bak-*)+ 工作区回执 + EFI.zip(11-04 快照),路径见 `candidate-manifest`。
- 当前挂载状态:该分区以读写方式自动挂载在 `/Volumes/OC`。本轮后续所有操作只读;不用时请弹出 U 盘,写入阶段另行授权。

## 4. boot-device-path 解码记录

- 节点链:PciRoot(0x0)/…/HD(PartitionNumber=8, StartLBA=0x2EFE1800, Size=0x0C969A88, GPT 签名 `F80829B0-14DA-4CC5-A576-669FC0E1475C`)/VenMedia(GUID `f7fc74be-7c0b-f349-9147-01f4042e6842`,vendor data `f97682cc-0b36-ab49-b440-affeb04dd4a0`)/End。
- HD 节点 = disk0s8(APFS 容器);VenMedia 节点为 OC 注入的 bless 路径,不含 ESP 信息 —— 所以 ESP 身份只能靠盘面内容判定(§1 已完成)。
