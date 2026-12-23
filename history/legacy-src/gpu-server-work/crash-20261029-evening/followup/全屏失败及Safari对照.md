# 22:21全屏失败与后续对照

用户明确：窗口播放正常，切换全屏就崩溃。22:21:40.655 WindowServer SIGABRT，boot UUID232D4D2D-D60B-483E-96BB-A2068D21B749，内核未重启。调用链同属MetalCompositeDetachedIOSurface -> render_scaled_iosurface_to_dest_internal -> WS::GVAInstance::transfer_image_async -> AVFPixelProcessCore_PrepareToTransferImages -> AppleGVACore+0x10d13 -> assert/abort。日志明确AVF_AcceleratorDataPathCreate失败。

结论：隐藏VPHAL scaler能力没有让WindowServer回退软件，属于失败绕过，已使用完整备份撤回到6291f574版本。原始插件NULL、后续VPHAL err11、此次DataPathCreate失败是同一处理链不同故障点，不能统称为已修复。22:18 BCS GPU Reset为独立记录，不用于替代22:21调用栈。

只读提取当前系统dyld cache中的SkyLight和AppleGVACore字符串/分析文本，未修改系统框架或共享缓存。尚无证据支持可用的全局GVA软件转换开关，未写猜测的系统参数，未启用实验VPHAL补丁。

下一对照仅保存Safari偏好WebKitPreferences.acceleratedCompositingEnabled=false。原值备份safari-compositing-before.plist，回退工具restore-safari-compositing.py。依据WebKit公开源码中acceleratedCompositingEnabled控制媒体加速合成，并结合本机既有WebKitPreferences.*偏好命名。此键是否被本机Safari采用以及是否阻止全屏GVA路径，尚待验证；不得以defaults读回0当作运行时生效证据。若未改变故障或明显拖慢网页，应恢复，不继续叠加键。

用户需正常退出并重开Safari后才做一次对照；未代用户结束应用、未重启、未自动播放/切换全屏。系统桌面GPU加速、声音、触控、亮度和光标、EFI未改。

WebKit来源：
https://github.com/WebKit/WebKit/blob/main/Source/WTF/Scripts/Preferences/UnifiedWebPreferences.yaml
https://github.com/WebKit/WebKit/blob/main/Source/WebCore/html/HTMLMediaElement.cpp
https://github.com/WebKit/WebKit/blob/main/Source/WebKit/UIProcess/Cocoa/WebPreferencesCocoa.mm
