# GGTT[0] 四参数写入值策略（离线组件）

`GGTTZeroArgumentGuard.hpp` 是纯C++17参数策略。没有硬件访问、OS调用、地址解引用、指针加法、偏移截断、全局可变状态或旧 `raWrite64b` flatten 路径。它不安装hook，也不是可部署睡眠候选。

## 精确规则与ABI

两个独立入口分别使用 `ManagerSnapshot` / `HookCaseControllerSnapshot`，不能互相隐式转换：

- `managerWrite64` 比较精确manager身份；
- `hookCaseControllerWrite64` 比较精确controller身份。

只有快照显式 `validated && enabled`、owner和GTT base均非空、传入self/base与该快照精确相等、完整64位offset恰为0、dummyPhys非零/4KiB对齐/小于4GiB时，把value替换为 `dummyPhys | 0x9`。其他情况下value原样。已有exact PTE仍调用原函数一次，不省略写入。

无论是否替换，原函数都以原self、原base、完整64位offset及选定value恰好调用一次。原函数类型固定为 `void(void*, void*, uint64_t, uint64_t)`；无返回值解释或伪造。`original`非空且ABI正确是调用者前置条件。

两个入口各自比较对应owner成员，没有把两个身份合成一个地址。共享的唯一判定helper是无副作用的dummy物理地址范围检查。

Pointer在本组件里只是opaque identity；非空检查不是映射资格。组件不自行判定指针canonical、对齐、仍存活或可访问，也不证明其真实指向GTT。host中的边界pointer token不被解引用，不能当作实际映射支持。

## 实际验证

运行 `python3 verify_host.py`：

- clang++ C++17、`-Wall -Wextra -Werror`，ASan/UBSan通过。
- 两个入口各60050次原函数调用，总600500断言；原函数是`noinline`已编译void stub，逐次记录四个完整参数及调用次数。
- 每轮都检查恰好一次调用、self/base/offset逐位保留，仅符合条件的value改变。
- 20000个固定种子的随机64位value迭代；目标写入与固定已知PTE比较，非目标offset/owner/base与原始native输入做原样差分。
- 显式覆盖disabled/unvalidated、错对象/owner kind/base、空参数/空目标、offset4/8、低32位为0但高位非0、最大64位offset、非法phys、最低0x1000和最高0xFFFFF000合法页、原value已经exact PTE、不同高位pointer身份和边界地址token。
- 另编译host policy object，`nm -u`无导入；保存最终汇编。两个独立入口均只在末端间接跳转到原函数，不调用外部helper。
- 编译/执行前后header、测试、host object adapter及验证脚本hash一致；结果在 `result.json`、命令及stdout/stderr在 `commands.json`。

## 尚未实现的绑定

快照按值传入只保证函数体使用自己的参数副本。**快照发布、获取、退休和回收尚未实现**；若共享快照在复制时被并发修改仍可能有数据竞争。调用者须另行提供安全发布、对象/映射所有权和整个原调用期间的有效性。

本组件没有解决所有native writer闭包、32位拆分写入、bulk restore、原生旁路或GPU消费者，也不证明64位硬件写原子性、PTE/TLB可见性、硬件ready、PM epoch、停止/唤醒绑定或避免正在关电时的访问。真实native四参ABI、对象布局、target指针来源、路由prefix和callsite仍由独立的精确原生分析提供。

没有kernel build、EFI/系统文件写入、驱动安装、电源设置或电源动作。当前仅可复用为后续设计的离线参数层。
