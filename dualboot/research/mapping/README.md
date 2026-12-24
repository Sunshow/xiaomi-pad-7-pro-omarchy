# 从启动参数到 Android 分区和启动状态

本目录把[第一阶段实验](../stage/)和本机已核对的两份 fstab、super 记录及服务配置放在一起检查。只在隔离容器中使用。测试没有打开真实设备、创建映射、运行厂商服务或写入系统分区。原始记录及厂商文件留在本机，未提供给实验程序的数据包括 Android 用户数据、文件密钥和真实动态启动参数。

## 哪个阶段选择哪个槽

- [replay.py](replay.py) 和 [tables.cc](tables.cc) 复用 AOSP 的 SlotNumberForSlotSuffix、ReadCurrentMetadata、CreateLogicalPartitions 和 CreateDmTableInternal。以已解码的两张 LP 表代替读取磁盘，记录传给映射表的线性段。每个物理偏移、逻辑偏移、长度和只读位都与原始记录对照。未验证文件内容、实际挂载、内核 device-mapper、校验树或硬件驱动。
- [mount.py](mount.py) 和 [mount.cc](mount.cc) 核对本机 init 的触发条件。按第一阶段和厂商表分别调用 AOSP 的 fs_mgr_update_for_slotselect，复用 fs_mgr_mount_all 跳过第一阶段、非本轮及原始分区的判断。只观察带 slotselect 的行及 /data。第一阶段假定选中 fstab.qcom，无设备树挂载表覆盖。
- [decisions.py](decisions.py) 和 [state.cc](state.cc) 从 Android 15 r1 摘取快照和存储检查点判断。文件、服务、锁和写请求只在内存中模拟。模拟当前槽 A。cp_commitChanges 只运行到首次请求确认启动，测试中对该请求计数。各分支单独调用，不能将它们看作完整启动时序。

## 结果

| 条件 | 结果 |
|---|---|
| 菜单提供单一的合成 A 配置 | 早期读取表 0，8 个系统分区共 15 段均覆盖 EROFS 声明范围。后续 modem、dsp、bluetooth 和模拟当前槽均为 A，模拟活动槽 B |
| 模拟 B 配置 | 表 1 的 8 项共 11 段。mi_ext_b 比文件系统声明少 50,622,464 B。两表分别有 2 项未带只读位的 COW，未观察实际写入 |
| 配置 A、命令行或已有属性 B | 系统按 A 选，固件和模拟当前槽按 B 选。相反冲突也可出现。设备树 B 还能使两阶段都选 B |
| 仅有 /sbin/recovery、普通 Recovery、充电、缺表 | 四组不进入普通挂载对照。输入来自 12 组第一阶段实验及 1 组成功菜单样本，余下 9 组均对照 |
| 无快照启动标记 | 参考代码不进入快照挂载分支。有标记且本次为更新源槽时，普通模式还会尝试写回滚标记 |
| 当前槽已成功且无 vold 检查点 | 参考代码不会因该检查点请求确认启动。当前槽未成功或特定重试文件存在时，若进入提交分支则可能请求标记成功 |

九组映射、九组两阶段选槽、九组快照和九组存储检查点样本通过。两项检查使用相同的九组挂载样本，不能计作真实开机次数。六份输入的损坏副本均被拒绝。平板实测仅包含对系统配置和标记目录的只读核对。详细限制及当前状态见[双系统进展](../../../docs/dualboot.md)和[验证记录](../../../docs/validation.md)。

## 复建

仅供具有相同本地资料的维护者。Ubuntu ARM64、G++ 13.3、C++20、ASan 和 UBSan。禁用网络、特权、外部挂载及设备透传。在容器 /tmp 下准备干净的 mapping26，放入本目录六份源码和 [check_slot_consumers.py](../check_slot_consumers.py)。所有参考文件先校验摘要，摘取时保留许可。编译生成的 C++ 和测试程序在临时目录自动释放。

1. 取 [Android 15 r1 fs_mgr](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/fs_mgr/) 下 fs_mgr.cpp、fs_mgr_dm_linear.cpp、liblp/utility.cpp、liblp/include/liblp/metadata_format.h、libfstab/slotselect.cpp、libsnapshot/snapshot.cpp，取同版本 [vold Checkpoint.cpp](https://android.googlesource.com/platform/system/vold/+/android-15.0.0_r1/Checkpoint.cpp) 并命名为 vold-15.cpp。均放在测试目录顶层。
2. 加入本机已核验的 super.json、first-stage.fstab、stage.log 和 vm-stage/ok/dual/result/serial.log。按 mount.py 的 INPUTS 放入四份已核对的系统文本。原始日志、元数据和厂商文件不得上传。
3. 从 mapping26 运行下列命令。输出只含场景、汇总及检查结论。脚本以输入摘要和实际已有参考实现为前提，不能用任意设备的相似文件替代。

~~~bash
set -euo pipefail
python3 -Bu replay.py | tee replay.log
python3 -Bu mount.py | tee mount.log
python3 -Bu decisions.py | tee decisions.log
~~~
