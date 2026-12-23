# KDP 协议独立核查

已复核父代理保存的固定commit源文件，hash在 `protocol-review.json`。这是源码协议核查；没有连接目标、发送探测包、调用内核或执行电源动作。公开源码不等于当前Kernel UUID已通过实机协议资格。

## 编码和格式

x86_64小端目标使用8字节header：byte0低7位为request、高位为reply；byte1为seq；bytes2–3为包含header的长度；bytes4–7为key。多字节整数按目标小端编码。不要直接依赖ARM主机C bitfield布局。CONNECT的两个UDP端口是例外，必须以网络序字节写入；LLVM通过htons后小端写入证明此规则。[协议头](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/kdp/kdp_protocol.h)、[LLVM编码](https://github.com/llvm/llvm-project/blob/e62835b3cd32dba35993ef840eed524dffe716d1/lldb/source/Plugins/Process/MacOSX-Kernel/CommunicationKDP.cpp)

| 请求 | 编号 | request总字节 | reply总字节/内容 |
| --- | ---: | ---: | --- |
| CONNECT | 0 | 12+greeting含NUL，建议最小13 | 12，u32 error |
| DISCONNECT | 1 | 8 | 8，无error字段 |
| HOSTINFO | 2 | 8 | 20，cpu_mask/type/subtype，无error字段 |
| VERSION | 3 | 8 | 24，version/feature/pad0/pad1 |
| READREGS | 7 | 16，u32 cpu+u32 flavor | 12+data，u32 error |
| READMEM64 | 20 | 20，u64 address+u32 nbytes | 12+actual data，u32 error |

VERSION的两个pad未在服务器handler内显式赋零，客户端应忽略其值，不能要求零。READMEM64自v11起存在；当前所审XNU报告v12，单包数据上限1024。BAD_ACCESS(4)也可能带部分数据，须标记不完整，不能把“有数据”当成功；完整成功需error=0且实际数据长度等于请求长度。[服务器处理](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/kdp/kdp.c)

## 会话和重试

初次等待连接的服务器仅接受seq0的CONNECT/REATTACH。CONNECT采用请求中的key，不为客户端生成新key；建议新会话用非零随机key并拒绝ALREADY_CONNECTED，不自动REATTACH。成功reply后服务器预期seq递增；重试必须重发完全相同packet/seq。服务器对expected-1重发上次缓存reply。客户端可采用固定5秒/3次的有限重试，但这是实现策略，不是协议强制值；同一次等待应有总截止，过期包不得无限延长期限。建议MVP限制每会话请求数小于250，避开8位序号回绕和旧包歧义。接收还应检查源IP/41139端口、reply位、request、seq、key和header长度。[UDP处理](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/kdp/kdp_udp.c)

key并非认证保证，服务器duplicate CONNECT主要比较seq/端口/key；客户端不能把“key匹配”描述为身份认证。

## x86寄存器和异常

公开x86实现对READREGS的cpu参数标为unused，flavor4读取当前 `kdp.saved_state`，不是任意CPU的状态；不能靠遍历HOSTINFO mask宣称读到了所有CPU。flavor5是零FP占位，非法flavor返回BADFLAVOR(3)、无数据。MVP建议仅cpu0/flavor4；x86_THREAD_STATE64为21个u64，共168字节。[x86处理](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kdp/ml/x86_64/kdp_machdep.c)、[flavor定义](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/mach/i386/thread_status.h)、[布局](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/mach/i386/_structs.h)

初次已停止目标的CONNECT成功后，控制流直接进入halted handler，不要求先收到/ACK一次异常。之后异常通知编号13、request位、key0，单条通知28字节；ACK仅8字节header，reply位+编号13+匹配异常seq，服务器才清ack_needed。MVP可不实现后续异常流程并明确限定初次halt会话；不得把异常通知误解为普通请求reply。

## 必须显式说明的副作用

**DISCONNECT不是纯粹关闭本地socket。** 服务器会清is_halted/is_conn；在非panic、非noresume分支，可能返回并继续执行CPU。因此不能默认在析构/结束时自动发送，也不能称它为无执行状态变化的只读操作。若目标范围严格不允许resume，应省略它；否则只能作为显式的结束会话动作，事先说明可能继续运行。panic/reattach条件又可能继续等待，不能承诺一定恢复。

CONNECT建立服务器会话，本身也改变连接状态。所审UDP handler的CONNECT路径位于已进入调试器的connection_wait；本核查未完成正常网络接收/异步触发入口的全闭包，不能单凭“不发SUSPEND”证明向任何运行目标CONNECT绝不造成停机。客户端应要求目标已人工确认停在KDP等待，不进行自动发现或连接，不实现REATTACH/SUSPEND/RESUMECPUS/写内存/写寄存器/断点/重启/转储控制。

本协议核查不证明WCH/AppleUserECM传输能够在内核停调度时轮询收发，也不证明ARM Linux客户端或当前目标内核已完成联机资格。
