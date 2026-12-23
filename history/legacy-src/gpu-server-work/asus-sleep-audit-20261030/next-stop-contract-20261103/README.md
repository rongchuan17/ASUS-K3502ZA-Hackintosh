# 原生 stop 调用契约隔离候选

本候选基于已在本机加载、日常功能正常的直接LRCA项目克隆，修复 `stopGraphicsEngine` 自定义wrapper没有区分原生电源关闭/服务退出与复位后重启行为的问题。它没有安装，没有新的native hook、PM握手、等待或MMIO代码；不构成本机完整睡眠路径覆盖或修复完成的结论。

## 范围与行为

新参数 `-ngreenasusstopcontract` 显式启用；仍要求原有 `-ngreenasuspanel`。

先匹配原生TGL UUID `BA3AA1C0-FE6B-33B3-9D85-73F848394E3D`、精确Mach-O头/代码布局、未路由stop入口、power选择器及两处直接调用窗。只有现有routeAll结束且 `patcher.getError()==NoError`、原stop trampoline非空，才发布可接受的运行基址。

现有stop wrapper入口从自己的frame0保存caller返回PC，识别：

| 原生调用原因 | 精确返回PC | 新行为 |
| --- | --- | --- |
| `IntelAccelerator::setPowerState(0,...)` | TGL base+`0x2aa6f` | 原native stop恰好执行一次，原机器返回值不变；跳过全部自定义reset专用pre/post |
| `IntelAccelerator::stop(IOService*)` | TGL base+`0x26463` | 同上，服务退出后不再执行restart专用工作 |
| 其他调用者，包括普通reset及显示模式切换 | 不匹配上述PC | 完整保留原wrapper行为 |

参数未启用、profile不匹配或路由状态未被接受时，保留原wrapper。旧stop函数全部原始源码仍位于新增短路分支后；移除四组允许插入及noinline属性，可逐字节还原到直接LRCA项目。其余43个原文件完全相同，包括原定时器、V116 GGTT worker、BCS、UI、D13、AUX、光标、NVRAM、除零保护和直接LRCA实现。

本轮比旧 `stop-poweroff-guard-v1` 更完整：旧候选只跳过power0的一次V155 RCS启用写入；本候选对两个精确native shutdown原因避开整个reset专用pre/post，普通调用者原行为保留。旧包与新包没有安装或试验授权上的继承关系。

## 证据与构建

候选 UUID：`80C95471-FEAC-3CCD-8FAA-782B89FC7164`。

二进制 SHA256：`f0b59874d7e42494ac93bf8ac4eeac3c5b8a198b2536e1173b7bdffd711beadd`。

- `verify_host.py` 抽取实际production guard和runtime计数函数，以ASan/UBSan运行。两个精确fixture为独立TGL文件和已有Aux KC detached text；验证120组编译guard差分，其中80次真实native CALL字节→Lilu型entry绝对JMP→编译guard、40次mode-change native尾JMP。覆盖参数启用/停用、admission成功/失败及5种原始返回值，均恰好调用original一次并原值返回；被识别调用者pre/post计数为0，其他调用者为1。
- 每个fixture有100000个分类样本、10000次畸形header及逐字节profile破坏检查。只执行 detached stub 和计数mock，未运行Apple函数体或硬件IO。
- `verify.py` 核验source逆变换、编译后frame0返回PC读取、两个精确PC比较、短路分支只有一次原stop调用且直接跳过旧body、RAX原值保留、只读OID、导入和签名。
- 完整构建46个源文件；编译前、编译后、签名后清单一致。273条警告与直接LRCA基线相同，没有新增警告或未定义符号。原Info和CodeResources保持相同，strict codesign通过。
- 只读状态为 `debug.ngreen_asus_stop_contract`，v1、96字节。包含requested/validated/enabled/error及两类入口、出口、legacy和native call计数。原生ABI是bool，遥测只暴露结果低8位；函数返回仍原样转发完整机器值。该状态不证明电源就绪、GPU idle或睡眠成功。

重跑：`python3 verify_host.py`、`python3 verify.py`。完整构建：在不存在 `candidate-build` 的隔离输出目录前提下运行 `python3 build.py candidate`。源码准备脚本只能用于未叠加的克隆，重复叠加会拒绝。

## 与实际睡眠路线的关系

精确原生代码证明power0调用该stop，但原生 `systemWillSleep` 通知本身没有直接call stop。历史IOPower快照没有独立IntelAccelerator节点，当前本候选也未查询本机IOPower或证明失败睡眠实际经过这两个PC。因此不能因为代码中修复了power0契约，就宣称覆盖当前完整睡眠复位；active route仍需另行确认。

此外，本候选没有暂停worker，没有覆盖所有原生GGTT写入者或GPU消费者，没有打开新的同步MMIO许可窗。没有新增睡眠/重启/关机动作，没有创建部署config或EFI安装脚本。下一步适合独立审查此native stop契约，再决定它与本机实际PM路径的关系；本目录不是已就绪的完整睡眠实验包。

原生顺序与caller证据可参考 `../pm-next-native/verification.json`、`../pm-next-native/native-ordering.asm`。本目录fixture与编译证据均固定在manifest中，不能把旧caller profile套到其他UUID。
