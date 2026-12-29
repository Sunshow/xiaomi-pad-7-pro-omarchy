# 从 A 返回 B 的两个独立风险

[cleanup.py](cleanup.py) 和 [cleanup.cc](cleanup.cc) 摘录 Android 15 r1 的快照清理与更新逻辑。24 组实验涵盖两个当前槽与每槽 12 种情况。合并已完成且已确认本次启动时，参考实现请求将另一槽标为不可启动。尚未确认时继续等待。没有更新状态的样本未见此请求。另一个接口在重置重启选槽策略时会请求设置活动槽和确认启动，未证明本机运行过该分支。

[return_path.py](return_path.py) 只接收不含 GUID 的属性摘要与先前的实验结果，用本机可见的 31 对分区建模。如果只增加成功位，两侧均有 0 项变化，但写回 GPT 仍有可能。若本次为 A、合并后请求停用 B，模型中只需改变 B 的一项就会影响默认返回。此结果以厂商接受请求、找到对应设备并实际提交为前提。见[验证记录](../../../docs/validation.md)。

在 mapping26 另放 Android 15 r1 的 [update_engine](https://android.googlesource.com/platform/system/update_engine/+/android-15.0.0_r1/) 三份输入，文件名和摘要见 cleanup.py。其余输入沿用[映射实验](README.md)的检查。只在隔离容器执行 python3 -Bu cleanup.py。以下两条可在本机项目根目录离线复核。


[merge_visibility.py](merge_visibility.py) 和 [merge_visibility.cc](merge_visibility.cc) 在隔离目录中扩展 [cleanup.cc](cleanup.cc)，从已核实的 Android 15 r1 [snapshot.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/fs_mgr/libsnapshot/snapshot.cpp) 取 WriteSnapshotUpdateStatus、直接返回 None 和 MergeCompleted 的分支，并沿用清理实验的原始函数。仅模拟状态文件和 HAL，使用旧格式字符串表示状态。没有运行厂商程序、完整的合并引擎或实际写入。定义 LIBSNAPSHOT_USE_HAL 的参考路径得到以下结果。

| 本次 A 的输入 | 对外合并状态 | 参考程序的动作 |
|---|---|---|
| 无状态文件，已确认启动 | 另行观察到 NONE | 在本次样本中没有请求停用 B |
| 状态为 None，已确认启动 | NONE | 没有请求停用 B |
| 状态为 MergeCompleted，已确认启动 | NONE | 请求停用 B |
| 状态为 MergeCompleted，尚未确认 | NONE | 等待确认 |

Initiated 和 MergeNeedsReboot 也会报告 NONE。Unverified、Merging、MergeFailed 会先设置 HAL 状态再写状态文件，前四种会先写状态文件。任一步失败都不能只用另一个来源判断。7 个写入状态各覆盖正常、状态文件失败和 HAL 失败，另测 A/B 各 4 个清理场景。重建时在 /tmp 下创建独立的 bundle-m40.随机串/mapping26 目录，按上面的 cleanup.py 准备相同输入，并放入这两份新增源码。运行 python3 -IBu merge_visibility.py。

2026-12-28 平板返回 #11 后，独立核对 misc 中的 Virtual A/B 状态为 NONE。metadata 的两个 F2FS 检查点有效，正常卸载。没有更新状态、回滚、快照启动、快照描述符和 vold 检查点。当前读数与第一行一致。启动命令仍为过去见过的 bootonce-bootloader，未修改。检查时点只约束本次实测，不能据此认定正常 HyperOS 启动一定保留 B。见[验证记录](../../../docs/validation.md)。


[boot_requests.py](boot_requests.py) 和 [boot_requests.cc](boot_requests.cc) 对照本机真实 rc 规则与 Android 15 r1 的 update_engine。在 ASan、UBSan 下使用内存记录代替 Android 的偏好文件、消息循环和启动服务。只运行选定的参考函数。对已核实的 [update_verifier](https://android.googlesource.com/platform/bootable/recovery/+/android-15.0.0_r1/update_verifier/update_verifier.cpp)、[更新动作](https://android.googlesource.com/platform/system/update_engine/+/android-15.0.0_r1/update_boot_flags_action.cc)和更新后统计处理仅做静态对照。模拟初始化在安排清理处停止，具体清理结果由上节独立实验给出。

| 场景 | 本次为 A、起始活动槽为 B 时的结果 |
|---|---|
| 初始化，新会话或服务重启 | 5 种输入未直接请求设活动槽或标记成功。4 种安排了后续清理。同次会话已完成更新的样本恢复到等待重启 |
| 上次记录为 B，版本相同 | 参考代码比较的是上次记录与本次槽。即使版本相同也可判断更新成功。没有读取平板的应用偏好数据 |
| 空闲时请求 ResetStatus | 本次模拟未请求改变活动槽。其他清理函数用替身，不推断实际存储写入 |
| 等待更新重启时重置，或直接取消切换 | 满足前置条件后先请求设 A 为活动槽，再请求确认 A。重复删除标志若失败可能提前返回 |
| 设活动槽后，确认调用或投递回调失败 | 可能返回失败，此时模型中的活动槽已经变成 A。上层调用成功也不能代替确认结果的回读 |

两槽分别跑 5 组初始化和 10 组重置。启动确认、停用另一槽、设置活动槽是不同请求。实际执行更新还会在下载动作之前安排更新启动标志。不能用取消更新、重置状态或安装 OTA 来试探能否安全回 B。实验没有运行更新下载、真实消息队列、偏好文件、APEX、挂载或设备服务。复建沿用上节 mapping26 的输入，额外放入以上两个参考文件、本机的 init.rc、update_engine.rc、update_verifier.rc 和两份新增源码。摘要见脚本，运行 python3 -IBu boot_requests.py。


从生产 Omarchy 只读提取 system_a 的三个程序。对照 ELF 中的依赖、加载时重定位、调用表、条件跳转与错误文本。以实际重定位和指令为准，工具自动标注的跳转目标有偏差。[原厂 GKI 对照](../linear/)确认了三个文件的解码。未执行任何小米程序，以下均为静态证据。

- update_engine 在合并结果为 5 的分支引用 MergeCompleted，随后请求停用编号为 1 减当前槽的槽。当前为 A 时，对应 B。结果为 0 的分支走找不到快照时的 CancelUpdate。这条分支和直接重置启动目标的调用不同。
- 同一程序的 ResetStatus 路径检查状态值 6，进入取消切换时，先将当前槽索引交给设置活动槽接口，成功后再请求标记启动成功。两处调用分别有错误分支。不能只看函数最后的返回值。
- update_verifier 对已确认的槽走退出分支。未确认时会根据检查点支持情况决定是否推迟标记。vold 提交路径受检查点状态控制。rc 中另一处 markBootAttempt 属于用户空间重启后的重新挂载。
- 当前记录中的 A、B 都成功，活动槽为 B，未观察到快照或检查点标志。以上证据缩小了风险范围，仍未覆盖小米所有调用者、动态服务、实际更新状态变迁、关机或重启。菜单尚未交给 Android 正常启动。

详见[验证记录](../../../docs/validation.md)。不要把原始厂商文件、压缩页或工具输出加入发布仓库。
