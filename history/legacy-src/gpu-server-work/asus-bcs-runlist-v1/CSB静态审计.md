# CSB静态审计

对照本机TGL加速器BA3AA1C0的原生ContextStatusBufferValidate（0x3c3e6）与定制xeCsbEventoInvalido：原生和定制均从已转换事件第二字提取(event[1]>>5)&0x7ff，并与context+0x7c比较。没有发现这里的上下文ID位移/掩码错误。因此不修改ID解码，不关闭guard，不把旧累计csbx=1当作本次原因。

processCSBDetail在0x3ca8e起读取原始Gen12记录并转换为Apple内部事件；原始事件不能直接按内部事件布局解释。应分别保留两种格式。

现有证据已确认：BCS索引32提交stamp4/5后硬件仍停在stamp3边界；运行列表位正确仍复现。尚未取得第一次异常CSB发生瞬间的当前/待处理槽、原始CSB及转换事件，无法判断丢失的是事件、上下文更新还是后续硬件提交。

后续若扩展诊断，只在已有processCSBDetail及guard封装里冻结首个BCS异常之前的有界记录，包含引擎类型、原始/转换事件、cur槽和两槽contextID、提交序号；不新增短函数跳板、不写MMIO、不改变guard分支。先核对与失败上下文6/索引32的对应关系，再决定功能修正。不能为了让报告消失而伪造完成或吞掉超时。

本轮未改EFI或系统驱动，未构建新的实机功能候选，未触发重启/睡眠。上一版运行列表功能候选仍应回退。
