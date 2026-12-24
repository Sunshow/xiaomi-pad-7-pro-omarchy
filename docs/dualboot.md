# 双系统现状与启动菜单诊断

截至 2026-12-24，国行小米平板 7 Pro（muyu，8 GiB / 256 GB）实测。

**临时菜单已连续十次直接启动 Omarchy。** 现在普通开机仍会从 B 槽启动生产内核 #11。要在两个系统间往返，已验证的方法仍需电脑和 Fastboot。平板菜单里的 HyperOS 入口保持锁定，请勿将实验镜像写入 `boot_b`。

## 哪些入口已经可用

| 入口 | 已验证的范围 |
| --- | --- |
| 原厂 Fastboot | B 槽 Omarchy → A 槽 HyperOS 2.0.107.0 → B 槽 Omarchy。Android 用户数据约 97 GiB，Linux 使用独立 128 GiB Btrfs 分区 |
| [原版 RAM / 04](../dualboot/uefi/) | 15 秒倒计时、音量键选择、电源键确认和按住音量下回 Fastboot 均通过。倒计时后看到了桌面，原版没有独立内核标识，无法排除中途重启 |
| [RAM / 05 及后续诊断](../dualboot/diagnostic/) | 早期版本最终回到生产 #11。#M18-C 首次确认临时内核运行到桌面，复测通过。#M19 至 #M26 沿用 RAM / 04 菜单界面，均使用单独构建的镜像 |
| [#M27](../dualboot/diagnostic/shadow/) | 只在隔离环境验证。检查设备树、命令行和两份启动配置，最终只启动 Linux。未上机 |

第一次从 B 返回 A 时，Recovery 报告无法挂载文件系统。测试机在独立备份后清除了 Android 数据，重新完成设置并进入桌面。**清除会删除数据，正常切换不需要执行。** 已复核用户 0 的小米更新程序处于未安装状态，其他更新通道未做全面验证。避免小米 OTA、回锁、写入 A 槽或覆盖已有分区表。

返回 B 后核对了只读根快照、两槽各六个启动镜像及 recovery_a。快照也在隔离环境做过文件级恢复比对。尚未实测从整套备份还原后启动。

## 如何确认菜单真正启动了哪个内核

菜单加载的诊断版和生产版使用同一个内核发行号。只看桌面、启动画面或 `uname -r` 都无法区分两者。[识别器](../dualboot/diagnostic/identify.py)先核对是否进入新会话，再交叉检查构建标识、此次开机唯一的 Linux 版本日志及内核 notes。它只识别此次研究的固定构建，缺少证据时拒绝判断。

| 版本 | 真机观察 | 能确认的范围 |
| --- | --- | --- |
| #M6 | 菜单出现，最终桌面为 #11 | 加载的对照内核没有留在最终会话 |
| [#M7](../dualboot/diagnostic/phases/) | 最后显示 5 | Linux 的 EFI stub 已退出固件启动服务 |
| [#M8](../dualboot/diagnostic/native/) | 显示 9 后重新出现小米标志 | 已完成早期页表初始化，随后发生二次引导 |
| #M9、#M11 | 出现早期英文日志，最终为 #11 | ITS 表过大的提示在正常开机也会出现，单凭该提示无法确定故障原因 |
| #M13 | A7 后 CPU0 报同步异常，随后内核崩溃 | 故障位于 sysfs 初始化期间。尚未进入用户空间或初始化 Wi-Fi 驱动 |
| #M15、#M16 | 分别显示 T0、W5，随后在 `__register_sysctl_table`、`sysctl_is_alias` 出错 | 两处局部采样通过，仍有其他代码发生异常 |
| #M17 | D0，观察区有 9 个异常块 | Linux 重定位前已发现差异，诊断程序主动停止 |
| #M18 | R0000 C0010，D0 仍有 10 个异常块 | 64 KiB 观察区在复制 FAT 前与基准相同，复制后已出现差异。这时还没进入板级 EFI 固件 |
| #M18-C | 两次 R0000 C0000，W5 至 W9 通过，运行到 `/init` 和桌面 | 使用 #M18 内核，只改变复制前的目标区缓存处理。另核对发送的镜像摘要来区分两版 |
| #M19 | 去掉早期诊断后直接到桌面 | 保留缓存处理及原生交接，确认无需早期探针也能启动 |

[#M18-C 的入口](../dualboot/diagnostic/native/shim_m18c.py)在复制前逐行清理并失效目标区缓存。与 #M18 相比，镜像只改了 57 字节。实测支持保留这项改动。尚无法确定旧数据由谁写入，也不能据此解释所有早期异常。详见[读屏与复建说明](../dualboot/diagnostic/native/)和[镜像校验值](validation.md)。

## 进入 Linux 后查明了什么

| 版本 | 平板上的结果 |
| --- | --- |
| [#M20](../dualboot/diagnostic/staging/) 和 [#M21](../dualboot/diagnostic/inplace/) | 最初预留的 32 MiB 没有覆盖原厂设备树和内存盘。改为保护它们的实际位置后，两份数据在菜单前和退出 EFI 启动服务后分别得到相同的 CRC32 |
| [#M22](../dualboot/diagnostic/ramdisk/) 和 [#M23](../dualboot/diagnostic/packed/) | 核对了两段归档、2,374 字节间隙、865 字节启动配置及尾部。#M23 首次在平板上解压并启动 Linux |
| [#M24](../dualboot/diagnostic/preload/) | 两套内核放进同一份临时镜像。EFI 加载并卸载原厂 Android 通用内核（GKI），随后执行 Linux。未把控制权交给 GKI |
| [#M25](../dualboot/diagnostic/modes/) 和 [#M26](../dualboot/diagnostic/xbc/) | 单行匹配无法区分某些带引号或注释的值。#M26 通过 Linux 启动配置解析器读到 `slot_suffix=_b` 和 `force_normal_boot=0`。这只是本次 Fastboot 临时启动的读数 |

## 为什么还不能从菜单启动 HyperOS

原厂引导程序先选槽。如果把 A 设为活动槽，下次开机就可能绕过 B 上的菜单。目标是在本次启动让 Android 使用 A，同时让下一次开机仍从 B 进入菜单。以下是三个独立问题。

1. **实际读取哪份内存盘。** [原厂 GKI 对照](../dualboot/research/initrd/)中，EFI 成功提供 A 后，内核仍用了设备树原地址指向的 B。只移除原地址时，EFI 读取失败可能导致内核崩溃。先构造并核验独立副本，再改树副本中的两个地址，4 字节和 8 字节地址的实验都读到了 A。
2. **内核能使用哪些内存。** [同一 GKI 的两种入口](../dualboot/research/memory/)在 QEMU 上行为不同。EFI 启动时，设备树少报 1 GiB，内核仍按 EFI 表统计 3 GiB，加入 `noefi` 也一样。按 ARM64 Image 协议交接时，总量随树在 2 GiB 和 3 GiB 之间变化。平板固件的静态分配表无法代表交接时的完整内存范围，仍需核对实际保留区。
3. **系统、固件和下次启动是否选对槽。** 两套 Android 逻辑分区共享物理块，不能把 B 视图当空闲空间。[第一阶段](../dualboot/research/stage/)和[分区映射](../dualboot/research/mapping/)实验发现，设备树、启动配置、命令行或已有属性冲突时，系统和固件可能混用两槽。只读检查本机 Boot Control 文件还发现，确认启动可能触发分区表写入。

**虚拟机的边界**　实验使用原厂内核、合成输入和测试用 PID 1。成功样本的早期和后期读数均为 A，模拟服务报告当前 A、活动 B。内存实验由 QMP 在外部复位，再验证默认进入 Linux。没有运行完整 HyperOS、挂载真实 Android 分区或验证厂商服务执行后的下次启动目标。

## 下一步与恢复条件

1. 用 #M27 临时启动 Linux，核对 `tree`、`line`、`XBC`、`trial` 和 `copy`。候选副本只用于读取和比对。即使读到 A，仍需排除旧内存盘地址和其他字段冲突。
2. 查明真实内存布局和两阶段挂载行为，分别验证本次槽、下次目标、启动确认与更新服务的写入风险。保留生产 #11、A 槽镜像和独立的 Fastboot 恢复入口。
3. 常驻前验证两个系统的正常重启、关机再开机、Android 启动中断后的返回路径，以及 Recovery 和充电模式。B 标记成功后，实测重试计数保持 4。这个数字无法预测剩余开机次数，也不能用作自动回退保证。

## 无需设备的检查

在仓库根目录使用 Python 3.9 或更高版本。测试仅使用合成数据，不读取本机启动日志、设备分区或平板备份。

```bash
python3 -B -m unittest -v dualboot.diagnostic.test_identify dualboot.research.test_slot_state
python3 -B -m unittest discover -v -s dualboot/diagnostic/native -p test_read_m15.py
```

全套 QEMU 实验另需固定内核、设备树和构建环境，详见[入口诊断](../dualboot/diagnostic/)。仓库不提供分区写入工具、厂商二进制、诊断镜像或设备专属配置。

[项目主页](../README.md) · [验证记录](validation.md) · [许可](../NOTICE.md)
