# RAM / 45 从菜单启动 HyperOS 的实机对照

> 临时实验记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

**这次启动停在 Android 挂载 `/data` 的阶段。** 原厂 A 槽随后正常启动。同一台平板已经通过电脑 Fastboot 回到原有的 B 槽 Omarchy #11。没有清除数据，菜单未安装到平板。不要将该实验包用于日常启动。进度见[验证记录](../../../docs/validation.md)。


| 启动路径 | 已观察到 | 验证边界 |
|---|---|---|
| 从 B 通过 Fastboot 临时加载菜单，手选 HyperOS | 原厂内核启动，八次 verity 初始化，原厂 init 进入第二阶段。约 3.82 秒时 vold 发起的 Keystore 操作返回 `-38`，随后 `mountFstab` 失败 | 看到小米标志后回到 Omarchy。Android 请求下次进入 Recovery 并显示清除提示，未进入桌面 |
| 用电脑切到原厂 A | 先到 Recovery。用户只选择重启进入系统。ADB 两次确认启动完成，八个 EROFS 挂载、加密的 `/data` 读写、SELinux Enforcing，用户 0 仍未安装系统更新应用 | 证明现有数据可以由原厂路径挂载。没有逐文件核对数据，也没有复测 Root |
| 从原厂 A 正常请求 Fastboot 后选 B | 回到生产 #11，13 份启动镜像一致，恢复请求为空。单独确认当前 B 的成功标记后两槽计数都是 6 | 这是电脑协助的往返。尚未验证从菜单正常进入 Android、关机或重启后返回菜单 |

Android 15 [KeyMint 错误定义](https://android.googlesource.com/platform/hardware/interfaces/+/android-15.0.0_r1/security/keymint/aidl/android/hardware/security/keymint/ErrorCode.aidl#65)将 `-38` 定义为 `INVALID_ARGUMENT`。实际参数及其来源仍未知。日志显示厂商 vold 随后尝试备份路径。**看到清除提示时不要清除数据，也不要为了重现报错重复启动这个镜像。**


- 核对过 A 的 GKI、20,026,575 B 厂商归档和两槽相同的 dtbo。vendor_boot 中四棵树只有第一棵的 model 字段差一个字节。运行时设备树还可能由引导程序修改。
- [原版 libavb 验证实验](../menuvm/)和本机 A 的 ADB 读数都对应 SHA-256、12,928 B 的四段签名元数据。#M44 的屏幕读数确认三项参数能送到检查内核。#M45 使用同一段生成逻辑，未能在 Android 内直接回读其全部属性。
- [版本对照](release.py)检查四段已验证记录的来源、边界和每个版本字段。boot、init_boot 和 vendor 记录的 OS 为 14，system 为 15，安全补丁均为 2025-04-01。boot 和 vendor 各有两个内容相同的补丁日期条目。


- 原厂 A 由设备自身引导，当前 init_boot_a 带既有 KernelSU 补丁。临时菜单运行在 B 的下载启动路径，用未打补丁的通用归档。原厂 A 启动完成时读到 `veritymode=eio`、`vbmeta.device_state=unlocked` 和 `vbmeta.avb_version=1.2`。#M44 报告的参数掩码 095 没有这三项。不能把 #M44 的读数当作 #M45 的 ADB 记录。
- 两个 v4 容器的外层头不同。A 的 `os_version` 解码为 14.0.0、2025-04，菜单继承打包器常量，解码为 14.0.0、2026-10。这不代表菜单的实际系统有 2026 年的安全补丁。
- [Android 启动镜像规范](https://source.android.com/docs/core/architecture/bootloader/boot-image-header)对 GKI v4 要求从 AVB 属性获取版本。小米这份镜像的头仍有非零字段。[引导程序职责](https://source.android.com/docs/core/architecture/bootloader)和[版本绑定](https://source.android.com/docs/security/features/keystore/version-binding)涉及早于内核的可信环境初始化。仅凭镜像头或用户态可见的摘要，无法确定本机实际向安全环境提供了哪些信息。没有据此修改日期、校验属性或安全策略。

[事件核对](evidence.py)按同一份内核日志的摘要及行号合并两份摘录，独立核对恢复请求、原厂 A 的两次 ADB 检查、Fastboot 槽位和 #11 回读。[异常对照](test_evidence.py)检查缺失、顺序、错误码和矛盾证据。原始日志、唯一分区标识及专用设备操作均留在本地。


[菜单](menu45.py)、[分离的移交目标](prepare45.py)、[打包](pack45.py)、[虚拟路径](routes45.py)和[副本核对](compare45.py)依赖前序实验的固定输入。默认等待 15 秒进入临时 Omarchy，手选 HyperOS 需两次电源确认。错误提示保留到用户操作。模拟器的目标不含进入 Android 的汇编，4368 和 4369 分别代表副本符合预期与刻意不符。两种结果都回菜单。16 组模拟路径、16 项入口和 23 组数据对照未验证真机加密存储。

后续的 [MUYU / 48](../../native/) 改为经原厂 A 引导，实测能正常挂载加密数据。
