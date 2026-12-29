# 原厂内核只读挂载八个 Android 系统分区的稀疏样本

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

[Android 15 参考函数](../mapping/) 先生成 A 的 15 个线性段。[geometry.py](geometry.py) 独立核对分区名、偏移、范围、只读属性和第一阶段挂载表。两个可以写入的 COW 记录不映射。缺项、重名、起点、偏移、写标志、槽后缀和元数据编号错误均拒绝。

[boot.py](boot.py) 在没有外接磁盘的 QEMU virt 中运行平板的原厂 GKI 6.1.75。[实验 PID 1](init.cc) 在 tmpfs 内创建临时稀疏文件，模拟容量 11,274,289,152 B 的 super。先用合成文件系统，再用[实机样本](metadata.py)。仅内存文件在准备时可写。只读 loop、只读 dm-linear 和只读 EROFS 三层分别检查容量、映射、只读状态和内容。挂载均禁止执行、设备节点和提权位。正常用例在重启前卸载全部目录、删除映射并解绑 loop。

| 测试 | 结果 |
|---|---|
| 8 个合成 EROFS 文件系统 | 内核返回的 15 行表和 30 个边界页吻合，8 个标记文件均匹配 |
| 偏移错误、跨段页破坏、错误文件系统头、内容串错 | 分别在表、边界、挂载和内容检查被识别 |
| 8 个实际系统分区的 30 页样本 | 15 段和 7 个跨段读取通过。8 个根目录的 103 个条目与独立解析一致，未计点和双点 |
| 修改实机样本的跨段页、首部或期望目录 | 前两个在页比较处拒绝，最后一个在枚举目录时拒绝 |
| 先注册 46 个原厂模块再检查真实样本 | 通用 virt 下均返回 0，样本挂载和清理通过。未接入真机控制器 |

**结论边界**　真实样本只有 120 KiB，缺省页为空洞。程序不打开目录中的子文件。未验证全量分区、校验链、真实 UFS 读写、厂商 init、启动服务或挂载后进入 Android。页面与原厂模块只在本地存放。虚拟机没有小米硬件，模块注册成功不代表能绑定、拿到供电或完成实际复位。


先在本机项目根目录核对既有材料，无需连接平板。

需要重新模拟时，使用已隔离的 ARM64 容器，无网络、特权、外部挂载及透传设备。工作目录为 /tmp 下的 bundle-m37.* / linear 两级目录。输入沿用 [mapping](../mapping/) 内的参考代码、两个已审核的表和第一阶段挂载表。另需本机校验过的 gki.raw、mkfs.erofs、pages.json、modules 目录和上级目录中 diskless/diskless.py 的归档函数。进度见[验证记录](../../../docs/validation.md)和本机日志。首次运行时选用全新的 trial2 目录。register.py 需要它生成的 plan.h。

~~~bash
python3 -IBu boot.py trial2
python3 -IBu register.py register1
~~~

[模块试验](modules.cc) 仅在通用虚拟机上使用内核默认校验。内核对模块签名、DebugSymbol 缺少兼容节点以及 miev 的状态有提示，详见[依赖核对](../mapping/early_modules.md)。不要用这些工具在平板上加载模块。


真机 [#M40](../../diagnostic/volumes/) 逐一挂载了真实 Android 系统。[tree.py](tree.py) 和 [tree.cc](tree.cc) 在 QEMU 把 8 个只读映射同时保留。先建立原实验的 8 个独立挂载，再用 MS_MOVE 把 system_a 放到模拟新根 /tree。/tree/system 是该卷上的原有目录，不能再把整个卷挂在这里。其余目标按两份挂载表的共同顺序放入新根。/tree/mnt 用单独的 tmpfs，不能在系统卷上新建空目录。原始 30 页样本外，补入已有 system_a 目录缓存中的第 206324 页。未实际切根。

| 最终布局 | 结果 |
|---|---|
| 8 个目标加一个绑定 | 8 处设备号和 103 个名字一致。/mnt/vendor/mi_ext 和 /mi_ext 的设备号和 inode 相同。检查了只读、禁止执行、设备节点和提权位 |
| 交换 system_ext 和 product | 两处设备号错误，只核对了其他 75 个名字 |
| mi_ext 仅挂在 /mi_ext | 主路径缺失，其余 99 个名字匹配 |
| 保留主路径但缺少绑定 | 103 个名字仍一致，独立检查识别了缺失的别名 |

每组撤销临时绑定与 tmpfs，逆序移回并卸载 8 个挂载，删除映射并解绑 loop。此处测试的是上述具体错位后的清理。任意内核错误、断电或中途崩溃均未覆盖。两份原厂挂载表中 31 条 EROFS 和 overlay 规则逐字段一致。额外的绑定没有 first_stage_mount 标记。22 条 overlay 中有 21 条引用小米扩展目录。实验未装入 overlay、运行厂商 init 或验证 AVB。

[services.py](services.py) 仅在另一轮无磁盘实验加入 3 个系统程序的本地压缩页。原厂 GKI 在只读、noexec 挂载下按原路径打开，逐字节与两种用户态解码结果比对。只比较普通文件内容，不载入执行。三个文件均相符。对本机启动状态的含义见[清理与启动请求](../mapping/return-path.md)。无普通文件的目录实验和单独的内容核对不能混用。

本地核对不需要连接平板。重新模拟需准备独立的 bundle-m40.随机串/probe，使用与 #M40 相同的隔离容器、GKI、diskless.py、geometry.py、metadata.py、super.json 和 pages.json。在其 tree 子目录放入 init.cc、第一阶段表、已核实的 plan.h、inodes.bin 和这里的三份新增源码。附加内容核对还需要同级 system 下仅限本机的稀疏输入与不可执行的解码文件。具体输入、失败和校验值见[验证记录](../../../docs/validation.md)。产物只可留在本机。

~~~bash
# 在上述隔离容器的 probe 目录运行。每次使用新目录。
python3 -IBu tree/tree.py tree/trial3
python3 -IBu tree/services.py tree/trial4
~~~
