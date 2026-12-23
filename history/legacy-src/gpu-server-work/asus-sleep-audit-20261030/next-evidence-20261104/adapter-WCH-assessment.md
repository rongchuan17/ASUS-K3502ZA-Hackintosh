# WCH USB 网卡与 KDP 资格核查

本轮只读采集和查阅资料。未修改网络、启动参数、EFI或电源状态。

## 当前结论

**普通有线SSH资格已通过，KDP资格仍未成立。** 09:32初次读取时媒体为inactive；09:44接线后已是 `en0`、`192.168.5.129`、100baseTX full duplex active，到Linux `192.168.5.2` 的路由使用en0，根代理已SSH成功。普通网络成功不等于内核停止调度时仍能轮询收发。时间序列见 `../two-machine-debug-20261104/target-link-20261104-094416/` 和 `status.json`。

已知一张物理 WCH USB 网卡，VID/PID `1A86:E396`、设备版本 `073A`，名称 USB 10/100 LAN。USB接口为通信类2/subclass6及数据类10，属于当前实测的 CDC-ECM 配置。实际服务链为：

`IOUSBHostDevice → AppleUserECM.ctrl/.data → IOUserNetworkEthernet → IOSkywalkLegacyEthernet → en0`

控制、数据接口重复带相同VID/PID不代表三张物理网卡。证据为 `adapter-20261104-093241/receipt.json` 及原始IORegistry。

## 芯片型号的确认边界

WCH公开驱动库描述 CH336/CH339/CH396/CH397 百兆系列；其当前ID表明确标注厂商模式 `5396` 对应CH396、`5397` 对应CH397，但没有 `E396`。因此本轮只确认WCH百兆CDC-ECM设备，**没有从官方资料确证 E396 对应的具体硅片型号**，不能把它写成已证实CH396或CH397。bcdDevice不是已读取的芯片ID。[WCH驱动源码](https://github.com/WCHSoftGroup/ch397_linux/blob/main/driver/ch397.c)

WCH的CH397说明提到标准CDC-ECM模式，这与该类产品免驱工作方式相符；这不是本设备精确型号绑定证据。[WCH README](https://github.com/WCHSoftGroup/ch397_linux/blob/main/README.md)

## 普通网络与内核调试的差别

Apple定义的KDP provider须提供独立的轮询发送、接收处理；驱动的debugger收发函数可能在主中断上下文调用，不可等待普通线程、阻塞或分配内存。这是调试传输的特定实现要求，普通TCP/IP收发不能替代。[Apple IOKernelDebugger](https://developer.apple.com/documentation/kernel/iokerneldebugger)、[Apple网络控制器源码](https://github.com/apple-oss-distributions/IONetworkingFamily/blob/main/IONetworkController.cpp)

AppleUserECM属于本机实测的DriverKit用户态链，Apple官方说明DriverKit驱动运行于用户空间；NetworkingDriverKit支持USB以太网的普通驱动模型。这些资料没有提供该实测路径的KDP轮询实现承诺。[DriverKit](https://developer.apple.com/documentation/driverkit)、[NetworkingDriverKit](https://developer.apple.com/documentation/networkingdriverkit)

后续精确KC核查又找到IOSkywalk自己的KDP轮询框架，因此“没有IOKernelDebugger”不能排除所有KDP后端。Legacy桥的继承槽和独立框架应分开核查，精确结果见 `network-polled-backend/`。目前没有找到本张AppleUserECM设备的已验证具体轮询实现，所以仍不能把这张卡列为可用KDP设备。**这是资格未成立的结论，不是对芯片在任何驱动/配置下绝对不支持的证明。** 无IOKernelDebugger本身也不充分证明全部硬件能力。

## 下一步门槛

1. 第二台系统已实测为Linux 6.12.103 armv7l / Kwrt 25.12-SNAPSHOT，普通有线SSH通过；该机没有LLDB。客户端限制见 `Linux-KDP-client.md`。
2. 寻找当前精确驱动中的KDP provider及轮询收发实现证据，或改用已确认支持的独立传输。只有网线连接、en0出现、ping成功，都不满足这一层。
3. 传输资格成立后再准备清醒状态的受控KDP连接与符号化；不得靠再次睡眠或触发panic来猜测它是否支持。

Apple的XNU说明也将Ethernet/Thunderbolt/serial支持限定为依硬件而定，并要求选定调试接口。本轮没有实施其中的启动参数步骤。[Apple XNU](https://github.com/apple-oss-distributions/xnu/blob/main/README.md)
