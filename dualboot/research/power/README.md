# 普通重启和启动消息

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

[回放程序](replay.py)只在隔离容器里读固定版本的三份 AOSP 源码，取 HandlePowerctlMessage、CommandIsPresent 和三段启动消息选择逻辑。[记录器](replay.cc)用内存替代启动消息读写、属性、关机队列和最终重启。没有调用 Android 服务、真实设备节点或重启系统调用。原始函数仅在本地构建目录组合，不向仓库复制。


两种原始消息分别为空和此前在平板读到的 bootonce-bootloader。再分别模拟消息写入返回成功与失败。每种组合均检查 11 组命令，共 44 项。按 Android 15 r1 提取的控制流，有以下差异。

| 请求 | 启动消息的处理 |
|---|---|
| 普通重启、用户重启 | 不读写消息，原值保留。记录到一次关机流程 |
| 用户关机、热关机 | 不读写消息。用户关机要求检查文件系统，热关机不要求 |
| 用户空间重启 | 转交用户空间流程，不进入这里的整机关机队列 |
| 进入引导器 | 尝试读取。已有命令时不再提交，即使提交返回失败也继续请求重启 |
| Fastboot | 仅在不支持动态分区的对照中与上一行相同。动态分区对照请求写入 Recovery 启动选项，写入失败就提前返回 |
| Recovery 或静默启动 | 读取现有消息，已有可识别命令时保留。空命令时请求写入，失败提前返回 |

无效命令作为负对照。信号导致的崩溃另有处理路径，取决于构建及运行状态。不能从普通重启模型推断中途复位的行为。检查范围止于进入关机队列与记录参数，未覆盖 vold、设备驱动、厂商行为和 ABL 怎样处理残留消息。当前 B 活动和启动消息属于两个不同的观察项。不要尝试清除旧消息或写入新值。见[验证记录](../../../docs/validation.md)。


重新运行需在没有网络、设备和宿主机目录透传的实验容器下，新建 /tmp 下的 bundle-m43.随机串/power 并放入两份源文件、[reboot.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/init/reboot.cpp)、[reboot_utils.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/init/reboot_utils.cpp) 和 [bootloader_message.cpp](https://android.googlesource.com/platform/bootable/recovery/+/android-15.0.0_r1/bootloader_message/bootloader_message.cpp)（本地名 message.cpp）。用 python3 -IB replay.py 编译运行。源码哈希在脚本中固定。
