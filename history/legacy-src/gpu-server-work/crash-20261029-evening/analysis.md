# 2026-10-29 晚间崩溃分析（中国时区）

20:06:04.846 WindowServer PID207 在 AppleGVACore 像素缩放/传输路径报 createGPUAccelerator, plugin == NULL，随后 __assert_rtn → abort/SIGABRT。报告 captureTime20:06:04，生成时间20:06:26。BootSession7526E953-DEEB-4356-8CF4-E212C9B79F24。日志随后出现新WindowServer PID1603，不能把苹果标志直接当内核重启。用户确认全屏视频时发生并返回登录界面。

调用链 MetalCompositeDetachedIOSurface → render_scaled_iosurface_to_dest_internal → WS::GVAInstance::transfer_image_async → AVFPixelProcessCore_PrepareToTransferImages → AppleGVACore+0x497a/+0x46a0/+0x10fda → __assert_rtn。

/Library/GPUBundles 缺少 TGL VA 视频插件；/Library/Extensions 中的该插件是原始16.0.32，SHA256 d265f2038135c2c5c3649b621d9aea48cf1cb74a1fb36069bb1b3562b3750129。当前 RendererID 17301568=0x1080040；上游视频插件匹配要求0x1080080。现有默认NGreen去除IOGVA硬解广告的路径并未阻止WindowServer使用GVA像素传输；它只在-ngreengva开启时修正RendererID，存在未覆盖情形。

待验证修正：使用上游完整VA插件补丁，部署至正确搜索目录；让ASUS默认软件解码策略下的像素传输也匹配插件ID。保留V13光标修复、其他ASUS适配及默认不广告硬解的策略。不扩大显存或修改睡眠参数。编译候选不等于实机验证，pluginNULL是直接故障点，两个兼容缺口仍需部署后确认。

20:55:34 GPU Reset 2803/BCS报告出现在20:54:07新的启动之后，不能拿来解释20:06这次SIGABRT。该新启动UUID3E0C89CD-4C17-4914-AABF-80673C47A3D8，作为独立后续故障线索保留。
