# 当前 AirportItlwm 的 KDP 资格核查

**当前 Wi-Fi 未取得 KDP 传输资格。** 本轮给出了其旧式硬件调试回调没有具体实现的精确证据；未将其夸大为所有新 Skywalk 路径在任何配置下都不可能。

## 精确身份与实现

当前保存的实机加载清单中 AirportItlwm2.4.0 UUID 为 `AEF5621B-B1D8-3487-BC9D-92E035BC087E`，与305文件基线副本完全匹配。Info.plist表明它是laobamac定制构建；本轮没有拿上游源代码充当字节匹配的实现。

直接解析该Mach-O的外部重定位表证明 `AirportItlwm` vtable 的8个调试槽都继承 `IONetworkController` 导入：enable/disable(IOKernelDebugger*)、attach/detach、receivePacket、sendPacket、getDebuggerLinkStatus及setDebuggerMode。没有定义自己的同名硬件回调。

| 关键槽（从vptr算起） | 绑定 |
| --- | --- |
| 0x9f8 | IONetworkController::attachDebuggerClient |
| 0xa08 | IONetworkController::receivePacket |
| 0xa10 | IONetworkController::sendPacket |

进一步读取与当前加载UUID一致的BootKC：`IO80211Family` UUID `4184F404-9547-3499-A311-C1920829EA25`。`IO80211Controller` 的同8个槽也指向上述父类默认实现。精确 `IONetworkingFamily` UUID `0E40B82F-4995-3F34-9955-EC28B68057A2` 中默认sendPacket/receivePacket各26字节，仅构造日志参数后尾跳 `_IOLog`，未执行硬件轮询收发。

这些结论来自真实符号表、外部重定位和已验证的KC chained-format11指针解码。没有读取实机vtable内存，也没有执行驱动函数体。

## Skywalk边界

AirportItlwmSkywalkInterface确实继承IO80211SkywalkInterface及IOSkywalkEthernetInterface；普通输入轮询或普通收包API不能当作KDP收发。当前AirportItlwm和其精确IO80211Family图像中没有找到具体KDPPoller类、KDP注册导入或已定义的硬件调试收发实现。

另一项精确审计已确认系统IOSkywalkFamily存在独立KDP抽象框架，因此不能只根据上述旧式槽或缺少IOKernelDebugger而否认该框架。**本轮没有完成所有动态提供者和全部已加载图像的全局闭包；新Skywalk具体后端仍是“未找到/未验证”，不是“绝对不存在”。**

## 可复核产物

`python3 verify.py`：验证Airport的8项精确重定位、原生父类的8个chained slots、send/receive默认字节与IOLog目标及加载UUID。结果见 `verification.json`，输入和产物摘要见 `manifest.json`。

当前不应将en1选作已合格KDP设备；后续若有具体驱动持有的轮询发送、接收实现及绑定证据，可另行更新资格。本轮没有改变Wi-Fi、网络配置、启动参数、EFI、驱动或电源状态，也没有连接KDP、触发panic或执行睡眠。
