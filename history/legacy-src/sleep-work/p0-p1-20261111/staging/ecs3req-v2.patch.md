# -ngreenecs3req v2 钩子补丁草案(审阅稿,未并入源码)

目标文件:`src/NootedGreen-pm-repair/kern_green.cpp`
差异要点:把 0x04F2 请求从"原 PM1 写之前"改到"**原 PM1 写之后**",改用**信箱命令 0x8B**(CDT1=3),并加 **SLP_TYP=5 门控**。修复历史版三个封存原因:顺序错误、未限定 SLP_TYP、直写 XRAM 无原子性。

## 1. 新增辅助代码(放在 asusEcWrm 之后;预映射一次,热路径零分配)

```cpp
// ECW2 信箱窗口预映射(在安装钩子时调用一次, 保持 map 引用)。
// 热路径(SLP_EN 之后)只做 3 个字节写 + 可选轮询, 不做任何内存分配。
static volatile uint8_t *gEcw2 = nullptr;
static IOMemoryMap    *gEcw2Map = nullptr;

static bool asusEcw2MapOnce() {
	if (gEcw2) return true;
	constexpr uint64_t kEcw2Base = 0xFE0D0700ULL;
	constexpr uint64_t kEcw2Len  = 0x80ULL;
	auto *desc = IOMemoryDescriptor::withPhysicalAddress(
		static_cast<IOPhysicalAddress>(kEcw2Base), kEcw2Len, kIODirectionOutIn);
	if (!desc) return false;
	IOMemoryMap *map = desc->createMappingInTask(kernel_task, 0,
		kIOMapAnywhere | kIOMapInhibitCache, 0, kEcw2Len);
	desc->release();
	if (!map) return false;
	gEcw2Map = map;                     // 保留引用, kext 生命周期内有效
	gEcw2 = reinterpret_cast<volatile uint8_t *>(map->getVirtualAddress());
	return true;
}

// 信箱命令 0x8B = 主机睡眠请求(固件 0xEB2E: CDT1∈[3,5] -> 0x04F2=CDT1)。
// 返回 true = EC 已清 CMD1(服务完成); false = 超时(≠ 请求无效: EC 会自行完成)。
static bool asusEcS3Req(uint8_t sleepType) {
	if (!gEcw2) return false;
	gEcw2[0x02] = sleepType;            // CDT1 = 睡眠值(3=S3)
	gEcw2[0x01] = 0x8B;                 // CMD1 = 0x8B
	gEcw2[0x00] = 0x0F;                 // ESEM = 0x0F(触发,最后写)
	for (int i = 0; i < 10; ++i) {      // 有界等待 ≤10ms
		if (gEcw2[0x01] == 0) return true;
		IOSleep(1);
	}
	return false;
}
```

## 1b. 安装处挂预映射(installAsusSleepCap 中, 路由成功后)

```cpp
	if (checkKernelArgument("-ngreenecs3req")) {
		asusEcw2MapOnce();   // 失败不致命: 运行时 asusEcS3Req 会返回 false 并记日志
	}
```

## 2. 包装函数改造(前后顺序交换)

```cpp
static uint32_t wrapAcpiWritePm1ControlCap(uint32_t pm1Control, uint32_t pm1Status) {
	const bool isSleepEn = (pm1Control & 0x2000) != 0;            // SLP_EN
	const bool isSlpTyp5 = ((pm1Control >> 10) & 0x7) == 0x5;     // SLP_TYP=5(S3)
	const bool doS3Req = isSleepEn && isSlpTyp5 &&
	                     checkKernelArgument("-ngreenecs3req");
	if (isSleepEn) {
		asusPtsMarkCmos(0x05);
		if (checkKernelArgument("-ngreenigpud3")) {
			asusPciForceD3Bus(0);
		}
		asusCaptureWakeVec();
		asusPciDStateCapture();
		asusCaptureNvsSlp();
		asusCaptureNvsHashSlp();
		asusCapturePmcon();
		asusCapturePmioPreS3(pm1Control);
		// 注意:原 -ngreenecs3req 的 WR_M(0x04F2=3)从这里删除。
	}
	// 先执行原 PM1 写(SLP_EN 生效,PCH 开始断言 SLP_S3#)
	uint32_t ret = FunctionCast(wrapAcpiWritePm1ControlCap,
	                            gOrgAcpiWritePm1ControlCap)(pm1Control, pm1Status);
	// 之后才提交主机睡眠请求:此刻 S3# 即将/已经断言,
	// EC 请求路径 0xB47A 看到 bit0 低才会继续(否则自我中止,安全)。
	if (doS3Req) {
		bool ok = false;
		for (int attempt = 0; attempt < 3; ++attempt) {   // 幂等重试,覆盖信箱服务延迟 vs VW 第二次轮询的竞争
			ok = asusEcS3Req(3);
			SYSLOG("ngreen", "ECS3REQ-v2: attempt=%d mailbox 0x8B CDT1=3 %s",
			       attempt, ok ? "OK" : "timeout");
			if (ok) break;
			IOSleep(2);
		}
	}
	return ret;
}
```

## 3. 判读矩阵(单变量睡眠轮)

| 结果 | 判读 |
|---|---|
| 睡眠成功、正常唤醒 | EC 常规入口轮询对 S4# 的判定被绕过,软件修复成立 |
| 仍复位,0x04F6=0xB4 | 进入了 S3 服务后才见 S4# 低(0xB9A1) → 深状态请求,不是入口误判 |
| 仍复位,0x04F6=0xB1 | 请求未及提交(时序竞争)或 S4# 更早 → 需加 S3# 轮询再试 |
| 0x04F6 无新增 | 请求路径未执行到 → 查 SYSLOG 的 ECS3REQ-v2 结果 |

故障后立即读回:`0x0492 / 0x1120 / 0x04F6 / 0x04FE / 0x0132 / 0x0E65 / 0x0E68`(见《软件侧追踪-经验综合与路线》§4)。

## 4. 前置验证与授权门槛

1. 先在 Linux S0 跑 `8b-verify`(N1/N2)确认信箱 0x8B 链与自我中止机制(已设计,见 8b-software-verify.md)。
2. 构建仅含本钩子的 kext(其它捕获功能全部不启用),boot-args 只加 `-ngreenecs3req`,其余 token 按当前 plist。
3. 单变量、AC、run.yaml 记录、一次普通启动先验收日用功能(加速/亮度/光标/拖窗/视频/声音/触摸/风扇)。
4. 回退 = 去 token 重启,无持久状态。

## 5. 待确认问题(审阅点)

- SLP_TYP 位域:PM1_CNT bit12:10;本机 `_S3={5,0,0,0}` → SLP_TYP=5(macOS 实测 PM1_CNT=0x3401 一致)。钩子同时满足 SLP_EN 才发,避免 S4/S5 误发。
- 时序:SLP_EN 后 CPU 存活窗口 ~ms 级;热路径零分配(预映射),3 字节写 ~µs,轮询 ≤10ms×3 次。
- **实测 S1 发现(2026-11-11)**:请求路径 0xB47A 入口有约 2 秒忙窗口(0xCBB2→0xD073 的 Timer1 超时握手,当 0x0EB0==0),期间 EC 主循环(含信箱服务与 VW 轮询)被占用 —— 对 S3 轮反而有利(VW 的 B1 判定在该窗口内不可能抢先);预期 EC 的 S3 入口序列会在 SLP_EN 后约 2 秒才执行,属正常。
- 唤醒方式:首轮用**电源键**(EC 硬件路径),不用 RTC 闹钟(历史闹钟唤醒路由未验证)。
- 与其余捕获功能共存:ecs3req 独立于其它 token;首轮只开 ecs3req。

## 6. S3 轮前附加步骤(2026-11-12 复核新增)

- **预清 0x04F6**:睡眠前用 WR_M 写 0x04F6=0(历史清零协议已实证),读回确认 0x00,再睡眠 —— 保证故障后读到的 B1/B4 是本轮新产生,不被旧值污染。
- 预记录 0x0492/0x1120/0x0132/0x0E65/0x0E68 基线(见阶段 4 读回)。
- 若 S3 轮后 0x04F6 无新码且机器行为无变化:查 `log show | grep ECS3REQ` 确认钩子执行(超时/OK 各次)。
