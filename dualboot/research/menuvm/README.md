# 从菜单进入原厂 Android 的隔离实验

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

[主程序](contract.py)只在无设备透传和网络的专用构建容器中运行。以校验过的原厂文件建立临时虚拟盘，使用 [Android 15 的 libavb](https://android.googlesource.com/platform/external/avb/+/android-15.0.0_r1/libavb/) 对同一盘进行验证。密钥指纹与最低版本来自本机实验。使用原版 GKI、原版通用归档和 QEMU 所需的厂商模块子集。虚拟 PCI 桥、测试属性和空白 metadata 仅用于实验。真实的 userdata 不接入。产物不能当作平板镜像。

| 日志 | 实际验证范围 |
|---|---|
| select2 | 从菜单确认到原厂第一、二阶段、late-fs、启动 vendor.boot-qti。缺少 misc，服务初始化未完成 |
| bad2、default2 | 传输受损后返回菜单和默认倒计时分别进入 #M36 的 /init |
| measure4 | EFI 验证 4 份签名元数据和启动输入，计算三项字段。其余 4 项来自完整虚拟验证。启动 4 个 APEX |
| invalid4、normal4 | 元数据被改且传输校验正常时停在 432E。可以选回 Linux。正常倒计时也进入 Linux |
| minimal5 | 使用 [RAM / 44 的参数生成代码](../../diagnostic/measurement/diagnostic.inc)和 29 键测试输入，原有 orange 保留，只加三项参数。虚拟机专用控制器改为 PCI。进入原厂第二阶段和 4 个 APEX |

[测量程序](measure.c)调用原版库。生成的是对指定版本及内存中三个输入组件的校验结果，没有读取硬件防回滚寄存器。它没有代替 Android 对当前系统分区的独立验证。两组启动都收到顶层 Success。measure4 对无独立签名的 system 卷尾改用整组校验树。minimal5 保留解锁属性，卷尾返回 VerificationError，日志没有改用内置树。[独立检查](footer.py)要求该卷尾的 256 字节描述与已验证的 vbmeta_system 中的描述完全相同，另查 8 个已加载的校验根和挂载点。不可将该告警记为独立签名通过。



[控制器核对](audit.py)将 UEFI 的两轮自动读盘与 Android 请求分开。完整观测中 Android 已向虚拟 metadata 写入。短样本在启动 APEX 后结束，不能据此推断更晚的行为。[验证记录](../../../docs/validation.md)记录原始运行命令、异常和摘要。


[预演](rehearsal.py)在构建时移除该分支的内核跳转和退出固件服务代码。保留原厂厂商盘、通用盘、UFS 路径和 29 键合成输入。只在副本选择 A 并补三项字段。完整 22,337,604 B 的摘要与主机独立计算值一致时，虚拟菜单收到预设的 4368。仅改变实验比较值的一个位时收到 4369。两个结果都回到菜单并停止倒计时。

QMP 在手选 Linux 前回读了原始 B 区、保护字及三段已释放区域。原件完整，三段均清零。两次都从菜单进入 #M36 的 /init，控制器只看到 EFI 读盘。这里只验证移交前撤销。完整厂商归档在普通 QEMU virt 上缺少 Gunyah 设备，移交后的情况见[验证记录](../../../docs/validation.md)。
