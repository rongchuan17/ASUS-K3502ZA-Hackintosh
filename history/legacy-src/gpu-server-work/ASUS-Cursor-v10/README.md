# ASUS K3502ZA 线性光标实验 v10

这是第一个针对v9新证据的修复实验，尚未实机验证。原生亮度、时序、音频和睡眠代码不改。

v9报告：2026-10-26 23:38:22，加载UUID正确；用户确认指针仍异常，SDR拖窗流畅度不变。
8份样本GGTT页表稳定且均指向原生光标分配内存，但aperture和backing像素不一致。
以fence起点0、X-tile 512字节×8行、pitch=11776复算，92672个可交叉核对像素全部一致（包含5634个非零像素）。
11776同时等于当前主平面stride 0x17 ×512。这是地址分块转换的强证据，不是显存地址猜测。
实际fence寄存器留待v10读取验证，不能提前声称已读到某个具体寄存器值。

## 修改范围

只新增启动参数 `-ngreenasuslinearcursor`。cursor256/pad/swcursor继续关闭。
基于已实际加载的v9源码，保留原生尺寸选择、硬件模式、位置和提交函数。
在原生图像转换成功、即将调用原生hwSetCursorState的唯一已验证调用点：

- 使用调用前冻结的源，按原生相同的透明标记/alpha预乘模型，重建当前槽的线性backing内容。
- 对写入进行CPU cache同步，再由原生状态函数提交。
- 不换成软件光标，不改GGTT，不关闭/重写fence，不新增物理映射，不替换controller里的指针。
- 原生通过aperture的写入仍会发生；本版是在提交前修正原生backing，是受控验证路径，尚非彻底替换原生写入路径的长期实现。

只在以下条件全部成立时写入，否则保留当前原生行为：

- 原生image/state/backing布局及调用点签名验证通过。
- 当前调用属于同一线程、同一framebuffer，未观察到并发图像调用。
- 64/128/256尺寸有效且无GPU缩放/旋转；源尺寸有效。
- descriptor类型、长度、64字节对齐和当前槽范围有效。
- 实际存在唯一覆盖光标槽的稳定X fence，pitch为11776且与当前X-tiled主平面一致。
- 当前槽每页PTE均稳定、有效、且仍匹配descriptor的mapped地址。

因此，若实际fence不符合预期，本版将不修改光标并报告原因，不强行清fence。
CLFLUSH/MFENCE用于本机ADL-H x86_64的CPU写入可见性，不是GPU TLB修复。
写后CPU复读正确不代表屏幕已修复，需要用户确认指针外观、形状切换和拖窗表现。

## 验证与使用

构建与ASan/UBSan结果见validation.txt。未改Downloads原项目。
安装脚本先完整备份EFI并逐文件验证，再替换Kext及只追加上述一个参数。
回退脚本恢复安装前Kext和config.plist；如config已被另行修改，会拒绝覆盖。
不自动重启。

重启后SDR、120Hz、默认小指针，无录屏；箭头/I形来回切换4轮，各停3秒。
观察是否不再重复/条纹，SDR拖窗是否保持流畅，再运行collect-v10.sh。
v10开启后aperture图像可能呈分块畸变，这是物理内存已被改为线性之后的别名视图；应判读backing PNG和v10状态，不能继续要求aperture与线性模型一致。

依据：Linux的GGTT fencing是CPU aperture去分块机制，不等同于GPU任务完成fence。
https://github.com/torvalds/linux/blob/v6.18/drivers/gpu/drm/i915/gt/intel_ggtt_fencing.c
