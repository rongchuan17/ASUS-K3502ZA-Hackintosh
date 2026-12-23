# 239 — TGL / ADL-P Gen12 OpenCL 编译器插件构建与验收报告

- **日期**：2026-12-18
- **适用机器**：ASUS VivoBook K3502ZA（i5-12500H `4P+8E` BIOS HT Off / Iris Xe 80 EU / 40 GB DDR4-3200 / macOS 26.7.1 `25G241`）
- **安装路径**：`/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib`（**零改动**任何既有驱动 Bundle、内核、Metal `Xe v29` 或 `01-当前已验证基线/`）

## 1. 根因定位
1. **缺失插件**：系统内 `AppleIntelTGLGraphicsGLDriver::initCvms()` 指向 `/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib`，该路径从未安装，导致 `clBuildProgram` 固定报 `-11 / Compile Server Error.`，Geekbench 7 OpenCL 11 项全为 `0`（总分 `1`，见 `1.pdf`）。
2. **苹果原版插件不可直接软链**：
   - `compileToDeviceBinary` 仅识别 Gen9/9.5 与 Gen11 ICL，拒绝 Gen12 设备（`Invalid Device.`）。
   - 反汇编确认原版存在 ABI 缺陷：向 TGL `libigc.dylib` 传入仅 4 字节栈变量的 `pSkuTable`（实际读取 `0xbc` 字节）及未初始化的 `fOclDriverVersion`。
3. **实机调试发现的两个关键细节**：
   - `AppleIntelTGLGraphicsGLDriver` 实际发送的 `cvmsKeys+0x08` 设备 ID 为 **`0x9a499a49`**（高低 16 位均为 PCI Device ID），已在 v2 中统一兼容 `0xXXXX9a49` / `0xXXXX8086`。
   - 系统常驻进程 `CVMServer`（`system/com.apple.cvmsServ`）会在内存哈希表缓存历史编译失败记录（`state=3, error=0x203`），安装/更新插件后需通过 `launchctl kickstart -k system/com.apple.cvmsServ` 刷新负缓存（已集成至部署脚本）。

## 2. 实现架构
- [xe_clvm_igc_plugin.cpp](source/xe_clvm_igc_plugin.cpp) + [xe_opencl_addc_fix.h](source/xe_opencl_addc_fix.h)：
  - 仅链接 `libc++.1.dylib` 与 `libSystem.B.dylib`，动态加载系统原版 `libCLVMIGCPlugin.dylib` 复用前端 OpenCL C→LLVM IR、`IGILCallReplace`、`runtime.cligc64.bc` BiF 与 `CFPropertyList` 元数据生成。
  - 动态重绑定原版插件 GOT 中的 `_dlsym`（无硬编码偏移），拦截 TGL `libigc.dylib` 的 `Create`/`Delete`，构造完整边界安全的 Gen12 `STB_CreateArgs`（`IGFX_TIGERLAKE_LP=0x21`、`IGFX_GEN12_CORE=0x11`、清零 `0x100` 字节 `pSkuTable`/`pWaTable`、完整拷贝 `0x6c6` 字节 `pGtSysInfo`）。
  - 在 `Translate()` 后对每个 `iOpenCL::SProgramBinaryHeader` 内核二进制应用 Gen12 `addc/subb` 非零目标子寄存器修正。

## 3. 验证与实机验收
- **双模式离线验证**：
  - Release `-O2`（[tests/offline_o2.log](tests/offline_o2.log)）：**`9/9 PASS (0 FAIL)`**，Gen12 IGA 0.15.17 全内核反汇编 0 错误、0 残留 `addc/subb` 缺陷。
  - `ASan + UBSan`（[tests/offline_asan_ubsan.log](tests/offline_asan_ubsan.log)）：**`9/9 PASS (0 FAIL)`**，0 内存错误、0 UBSan 告警。
- **实机 GPU 8 项综合测试**（[tests/live_opencl_post_flush.log](tests/live_opencl_post_flush.log)）：
  - **`8/8 PASS (0 FAIL)`**：含 20 步跨 EU 无 `clFinish` 串联一致性（`bad=0`，证实无需修改 `AppleIntelTGLGraphicsGLDriver`）、`clCompileProgram+clLinkProgram`、65,536 元素 32/64 位非 2 幂除法/取模（`bad32=0, bad64=0`）、SLM+barrier、`128×128 image2d_t`、BiF 数学+原子操作、50 轮连续 FMA 压测（`0.014 s`）。
- **Geekbench 7.1.2 OpenCL 实战验收**（[acceptance/geekbench7-opencl-acceptance.json](acceptance/geekbench7-opencl-acceptance.json)）：
  - 修复前（`1.pdf` / `v7/gpu/518260`）：总分 **`1`**（11 项全 `0`）。
  - 干净后台 CLI 实测（[tests/geekbench_opencl_diag.log](tests/geekbench_opencl_diag.log) / `v7/gpu/518437`）：总分 **`6,781`**，0 新增 GPU 重置/超时。
  - 重启后 GUI 存档实测（`5711.pdf` / `v7/gpu/518601`，后台有 Safari WebGL 占 ~79% GPU 及 93°C 热墙）：总分 **`5,711`**（11 项全数通过校验，几何均值 `5711.21` 精确吻合，开机至今 `xe-rec-resets=0 / xe-wake-timeout-count=0 / xe-gpu-reset-diag-count=0`）。

## 4. 部署与一键回滚
- 状态查看：`python3 239-TGL-OpenCL编译器插件与执行修复-20261218/deploy/apply_or_rollback_xe_opencl.py status`
- 一键回滚：`sudo python3 239-TGL-OpenCL编译器插件与执行修复-20261218/deploy/apply_or_rollback_xe_opencl.py rollback`（移除 `/Library/GPUBundles/XeOpenCL` 并刷新 `CVMServer`，完全恢复安装前状态）
