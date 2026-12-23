# Linux 端 LLDB/KDP 客户端核查

## 当前结论

**不能把“Linux 装有 LLDB”当成已有可用 KDP 客户端。** 本次核对的 LLVM 上游 main 中，MacOSX-Kernel 目录虽然由Process总表列入，但其 `lldbPluginProcessMacOSXKernel` 库仅在 `CMAKE_SYSTEM_NAME` 匹配 Darwin 时实际创建。因此未经修改的这套上游构建在Linux主机上不构建ProcessKDP插件。[上游Process构建表](https://github.com/llvm/llvm-project/blob/main/lldb/source/Plugins/Process/CMakeLists.txt)、[KDP构建条件](https://github.com/llvm/llvm-project/blob/main/lldb/source/Plugins/Process/MacOSX-Kernel/CMakeLists.txt)

这是所核对上游版本的构建事实，不是对每个Linux发行包、历史版本或定制构建的证明。不能直接让用户安装某个发行包后假定可用；自行编译未经修改的同一上游也不会自动解除Darwin条件。若坚持Linux主机，需核对实际定制插件，或进行单独的移植、构建和协议验证；本轮没有验证该移植可成功运行。

采用当前上游现有构建路径时，Darwin/macOS端会构建该插件；这使另一台Mac成为较直接的客户端路径，但仍不能补足华硕网卡侧尚未成立的KDP轮询资格。仅从协议上不能断言“任何Linux客户端都绝不可能”。

## help命令有假阳性

`kdp-remote` 命令别名在CommandInterpreter中注册，展开为使用 `kdp-remote` 插件的UDP连接；该别名注册并不受上述Darwin插件构建条件保护。因此 **`help kdp-remote` 能显示说明，不证明相应ProcessKDP插件存在**。[命令别名源码](https://github.com/llvm/llvm-project/blob/main/lldb/source/Interpreter/CommandInterpreter.cpp)

真正的ProcessKDP插件名是 `kdp-remote`。其初始化注册插件和同名日志通道；DebuggerInitialize创建 `plugin.process.kdp-remote` 设置，属性定义中包含 `packet-timeout`。[插件注册](https://github.com/llvm/llvm-project/blob/main/lldb/source/Plugins/Process/MacOSX-Kernel/ProcessKDP.cpp)、[属性定义](https://github.com/llvm/llvm-project/blob/main/lldb/source/Plugins/Process/MacOSX-Kernel/ProcessKDPProperties.td)、[日志通道注册](https://github.com/llvm/llvm-project/blob/main/lldb/source/Plugins/Process/MacOSX-Kernel/ProcessKDPLog.cpp)

## Linux本机只读探针

以下命令分别运行，保留版本、完整stdout/stderr和退出码；某条失败仍继续其他项。无需sudo、安装、目标IP或网络配置；不连接华硕、不暂停内核。

```sh
command -v lldb
lldb --version
lldb -x -b -o 'help kdp-remote' -o quit
lldb -x -b -o 'settings show plugin.process.kdp-remote.packet-timeout' -o quit
lldb -x -b -o 'log list kdp-remote' -o quit
```

`-x`跳过lldbinit，`-b`执行命令后退出；参数由LLVM手册核对。上述设置读取及日志列表是本地能力查询，**没有运行kdp-remote连接命令**。[LLDB手册](https://lldb.llvm.org/man/lldb.html)、[日志列表实现](https://github.com/llvm/llvm-project/blob/main/lldb/source/Commands/CommandObjectLog.cpp)

| 结果 | 可得结论 |
| --- | --- |
| 没有lldb | 本机尚无该客户端；先记录，不擅自安装 |
| 只有help成功，属性或日志通道缺失 | 命令别名存在，实际KDP插件未获确认 |
| packet-timeout属性及kdp-remote日志通道均存在 | 是实际插件注册的更强本地证据；仍未证明远端连接、协议兼容或取证可靠 |
| 版本旧、命令路径不同或报错不明确 | 按该版本重新核对；不要仅由退出码0判通过，部分错误可能写在输出中 |

当前Mac端另执行了相同命令作语法正例，结果在 `Linux-KDP-client-macos-reference.json`；这份记录明确不是用户Linux机器的实测。根代理已通过有线SSH实测用户Linux：6.12.103、armv7l、Kwrt 25.12-SNAPSHOT，未找到LLDB。见 `../two-machine-debug-20261104/status.json`；没有安装软件或修改网络。故本机目前连普通LLDB客户端都未具备，更不能因上述Mac正例假称Linux有KDP插件。

即使客户端插件存在，也须分别通过目标驱动轮询能力、链路和清醒受控连接资格。此前未合格的AppleUserECM用户态链不能由客户端侧有插件而自动变成调试传输。本轮不改华硕debug参数，也不以睡眠、panic或重启作为客户端能力检查。
