# 最新Issue #4与本机调度器核对

已读取最新作者回复：
https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe/issues/4#issuecomment-6514310527

作者指出repo的ngreenSched=4对应IGScheduler4，应检查V44。这个建议需要与原生驱动后续处理区分。V44只记录NootedGreen注入的选择值，不能单独证明实际创建的类。

## 本机二进制给出的确定原因

AppleIntelTGLGraphics UUID BA3AA1C0-FE6B-33B3-9D85-73F848394E3D：
- 0x27a68起读取GraphicsSchedulerSelect，合法的3/4/5写入accel+0x1190的bits23..25。
- 0x27ac8加载字符串-disablegfxfirmware，0x27ad4调用PE_parse_boot_argn。
- 参数存在时，0x27af8清除该字段，0x27b00 OR 0x02800000，即5<<23，再在0x27b07写回。
- 原生工厂0x563c2读取相同字段：4跳转IGScheduler4::withAccelerator；5跳转IGScheduler5::withAccelerator。

因此当前ngreenSched=4 + -disablegfxfirmware实际选择5是原生驱动的明确覆盖行为，不是诊断误读，也没有证据表明参数解析失效。与本机诊断事件51字段5、报告Host Preemptive、IGScheduler5相关提交/忙等封装实际产生计数相互印证。

## 为什么不直接删-disablegfxfirmware

原生IGScheduler4::loadFirmware(0x1dff2)创建IGHardwareGuC。项目最新源码对非真实TGL的loadGuCBinary仍只返回1，未实际调用原生固件加载。移除禁用参数并选择4会改变固件与调度路径，不是单纯去掉一项无关选项，不能保证启动或修复BCS。

上游最新源文件：
https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe/blob/main/src/NootedGreen/kern_gen11.cpp
上游文档仍同时给出-disablegfxfirmware与ngreenSched=4，且用4描述host路径，说明文档/注释不能替代精确二进制的最终选择：
https://github.com/JulioNectar/Hackintosh-XPS13Plus-IrisXe-Tahoe/blob/main/docs/KERNEL-PATCHES.md

## 对继续修复的意义

- 修改ngreenSched=4为5但保留-disablegfxfirmware，不能形成真正调度器对照；预期有效路径仍是5。
- 应继续审查已经实际执行的IGScheduler5/CommandStreamer5的BCS提交、CSB完成事件，以及已有RCS忙等保护。
- 最新作者回复不能作为切换4能修复GPU重置/卡顿的证据，也不证明以前的睡眠故障由挂错调度器导致。本轮不进行睡眠测试。
- 确认了一个配置语义问题，不等于已经定位BCS重置根因。

本轮仅只读核对和保存证据，未修改EFI或系统驱动。
