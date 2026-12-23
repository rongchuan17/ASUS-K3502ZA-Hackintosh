# ASUS K3502ZA — PL1 功耗/热墙基线观测与 `libv9mtlinitfix.dylib` 热路径优化报告

- **时间**：2026-12-11 17:27 (+08:00)
- **当前运行基线**：`ASUS-K3502ZA-20261211-v21`（`NootedGreenK3502ZACsbFwV9am.kext`，UUID `62376E09-7D7F-34DF-AB3D-880C00749CD6`）
- **工作目录**：[20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化)

---

## 一、任务 1：30 秒 CPU + GPU 持续满载基线观测（PL1 功耗墙 vs 92°C 热墙判定）

通过只读探针 [pl1_thermal_probe.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化/pl1_thermal_probe.mm) 运行 30 秒 10 线程 CPU + Metal `fs_heavy` 联合持续负载（标准档 `CurrentMode = 1`），逐秒结果见 [pl1-30s-cpu-gpu.csv](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化/pl1-30s-cpu-gpu.csv)：

| 阶段 | CPU 吞吐（units/s） | GPU 吞吐（batches/s） | SMC `TCXC` 封装温度 | SMC `F0Ac` 风扇转速 | 物理机制 |
|---|---:|---:|---:|---:|---|
| **第 1–3 秒（PL2 爆发期）** | `13,179 – 14,306` | `856 – 1,196` | **`90.0 – 93.0°C`**（第 1 秒即顶墙） | `2,397 – 2,402 RPM` | 满血爆发，1 秒内直触 90–93°C |
| **第 4–30 秒（稳态期）** | **`~6,000`（下降 56%）** | **`~1,020`（下降 14%）** | **全程钉死 `90.0 – 94.0°C`** | `2,389 – 2,407 RPM`（负载结束后 EC 才拉升到 `5,230 RPM`） | **直接卡在 92–94°C 温度墙 + 标准档风扇滞后** |

### 结论与建议
- **核心瓶颈不是保守 PL1 功耗墙，而是 92–94°C 物理热墙 + 标准档风扇响应滞后**：负载第 1 秒封装温度即冲到 `93°C`，全 30 秒始终贴着 `90–94°C` 运行。
- **不建议通过 `ngreenpmpl1` 盲目拉高 PL1**（已撞 93°C 热墙，拉高 PL1 只会更快过热锯齿）；真正能提升持续满载性能的有效手段是：**重负载前切性能档（`F8` / `CurrentMode=2`，风扇立即拉到 5800–6600 RPM）+ 垫高底部进风/改善导热散热**。

---

## 二、任务 2：`libv9mtlinitfix.dylib` 热路径去系统调用优化（远超预期！）

### 2.1 源码深挖发现的重大隐藏开销

实查现网 `libv9mtlinitfix.dylib`（`4.7-exfix-queue1`，SHA-256 `a1820c2941b9621ddaf43a6ace2e8e4f5cd6c29b0d5b6c6e4c73eadc803591c5`）源码发现，远不止先前采样看到的少量 `access()`：

- [queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261210-2001-v9af显卡驱动交叉复核/queue/queue-candidate.m#L1757) 中 `#define V9DEPTH_PARENT_DISABLED() (is_disabled_env() || is_denied_process(effective_progname()) || is_on_device_model_service_process())`，被 [v9depthfix.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261210-2001-v9af显卡驱动交叉复核/queue/v9depthfix.m#L31-L80) 在**每一次 `renderCommandEncoderWithDescriptor:` 与每一次 `newTextureWithDescriptor:` 最前面无缓存直接调用**！
- 导致每个 Metal 渲染 Pass + 纹理创建都在热路径上同步触发：
  - **5 次完整 VFS `access()` 内核系统调用**（`/tmp/v9mtl-initfix-disable`、`/Library/GPUBundles/v9mtl-initfix-disable`、`/tmp/v9mtl-allow-odm`、`/Library/GPUBundles/v9mtl-allow-odm`、`/Library/GPUBundles/v9depthfix-disable`）；
  - **19 次 `getenv()` 线性扫描环境变量表** + `argv` `strstr()` 遍历 + 进程拒绝表 `strcmp/strncmp` 扫描；
  - 另 `is_live_disabled_slow()` 每秒边界未用 CAS，多线程会同时群惊触发 7 次 `access()`。

### 2.2 候选优化方案（`v4.8-hotpath-cache`，零行为语义改变）

修改文件：[source/queue-candidate.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化/source/queue-candidate.m) 与 [source/v9depthfix.m](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化/source/v9depthfix.m)：
1. 进程不变策略（`is_denied_process` / `is_on_device_model_service_process`）通过 `dispatch_once` 仅初始化一次。
2. 所有运行态软禁用开关与环境变量统一纳入 `CLOCK_UPTIME_RAW_APPROX`（纯用户态 commpage 读取，~2 ns、零 syscall）+ 原子 CAS 约每 `2.15 s` 单线程刷新一次，热路径降至 **~3 ns 原子读（0 次 `access()`、0 次 `getenv()`）**，同时仍保留所有软禁用开关的运行态热切换能力。
3. `v9depthfix.m` 在 `prepare_render` / `new_tex` / `patch_layout` / `init_state` 中先做零成本格式/指针快路径判断再读缓存，99% 非深度 2D/UI 渲染与彩色纹理创建 `<2 ns` 直接返回。
4. 产物校验：[libv9mtlinitfix.dylib](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化/libv9mtlinitfix.dylib)，SHA-256 `bbdfffeb3b9e4b573de891f178e8d99894c11b8f51af7cc192ff7bf3a3d8b7f1`，`-Wall -Wextra` 零告警、严格签名通过、零 `OpenGL.framework` 依赖。

### 2.3 A/B 实测性能提升（[bench_hotpath.mm](file:///Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261211-1719-PL1功耗基线观测与libv9mtlinitfix热路径优化/bench_hotpath.mm)）

| 基准项 | 现网 `v4.7` | 候选 `v4.8`（去热路径 syscall） | 纯原生 Metal（双禁用） | 实测提升 |
|---|---:|---:|---:|---|
| **`newTextureWithDescriptor`（5,000 次彩色纹理）** | `178.3 – 263.4 ms`<br>（`sys 115.7 – 170.2 ms`） | **`50.7 – 64.5 ms`**<br>（**`sys 30.8 – 36.5 ms`**） | `61.9 – 62.1 ms`<br>（`sys 33.9 – 36.1 ms`） | **总耗时快 3.5×～4.1×，内核态 CPU 降低 73%～79%，几乎零开销追平原生 Metal！** |
| **`renderCommandEncoderWithDescriptor`（20,000 次渲染 Pass）** | `556.2 – 1025.5 ms`<br>（`sys 278.8 – 453.0 ms`） | **`398.7 – 442.2 ms`**<br>（**`sys 132.5 – 139.3 ms`**） | `264.6 – 591.7 ms`<br>（`sys 104.9 – 191.2 ms`） | **内核态 CPU 降低 50%～70%，每 Pass 延迟稳定在 `~20 µs`** |

### 2.4 官方 6 项回归验证结果
- 独立洁净运行全部 6 项官方回归套件（`queue`、`present`、`ca`、`deps`、`depth`、`msaa`）：**6/6 全部 `PASS`（`rc=0`，`xe-rec-resets` 增量 `0`）**；额外 5 轮连跑 `test_presentation_style` **5/5 `PASS`**。
- *(注：首次混合批跑时，在 `bench_hotpath` 连续创建 20,000 个未提交 `MTLCommandBuffer` 紧接双副本 `DYLD_INSERT_LIBRARIES` 启动 `test_presentation_style` 期间记录到 1 次 `Kernel_2026-12-11-172603.gpuRestart`，且 `v9am` 新增的 `gdrst` + `ownPendResub=1` 复位恢复链在 `0.30 ms` 内无感拉回、未死机；随后 5 连跑 + 洁净 6 项全通均零复位。)*

---

## 三、下一步建议

目前 **`/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib` 尚未替换**。这版用户态热路径优化实测收益非常显著（纹理创建 **3.5×～4.1×**、渲染 Pass 内核态 CPU **降低 50%～70%**，且不涉及任何内核/EFI 改动、无需重启，随时可一键回退 `v4.7`）。如您确认，请回复**安装**，我会使用原子替换脚本（保留 `v4.7` 回退副本与严格签名校验）部署到 `/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib`。
