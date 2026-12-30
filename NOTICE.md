# 来源与许可

Sunshow 编写的独立工具、文档和原创配置按 [MIT](LICENSE) 发布。各上游贡献者保留其著作权。下列第三方内容和派生部分适用相应上游许可。

| 内容 | 来源与适用许可 |
| --- | --- |
| [Linux DTS 补丁](patches/linux) | [yym108 的设备树补丁集](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/tree/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel/patches) 中 `sm8635-xiaomi-muyu.dts` 标有 `SPDX-License-Identifier: BSD-3-Clause`。保留 [BSD 3-Clause](LICENSES/BSD-3-Clause.txt) |
| [临时开机菜单](dualboot/uefi/) | 构建时使用 [uefi-sheng](https://github.com/UniXNU/uefi-sheng/blob/f8cd5789f33614fabee0901fbb512b050efbaa58/LICENSE)（BSD 2-Clause，部分文件另有许可）和 [UniXNU](https://github.com/UniXNU/UniXNU/blob/24d4779e28a6536f18d42bdcb1ea5ce8f5a09009/LICENSE)（BSD-2-Clause-Patent）。[源码清单](dualboot/uefi/sources.lock)记录各依赖的仓库、提交与归档摘要。构建时修改的上游副本保留原许可，仓库不附带上游归档或生成的固件 |
| [启动检查](dualboot/diagnostic/)和[设备树副本实验](dualboot/research/initrd/) | 使用 [libfdt](https://github.com/devicetree-org/pylibfdt/tree/cfff805481bdea27f900c32698171286542b8d3c/libfdt) 读取设备树。虚拟机实验还使用 `fdt_wip.c` 修改树副本。保留 [BSD-2-Clause 许可与版权](dualboot/diagnostic/NOTICE.libfdt)。依赖沿用 [sources.lock](dualboot/uefi/sources.lock) |
| [Linux 入口和内核诊断](dualboot/diagnostic/native/) | Linux 侧改动按 [GPL-2.0-only](LICENSES/muyu-GPL-2.0.txt) 提供。[#M11](dualboot/diagnostic/native/overlay_m11.py) 和 [#M19](dualboot/diagnostic/native/overlay_m19.py) 的入口汇编改编自 Linux v6.1 [efi-entry.S](https://github.com/torvalds/linux/blob/v6.1/arch/arm64/kernel/efi-entry.S)，保留 Red Hat 和 Mark Salter 的版权与署名。独立工具和测试按各自文件头的 SPDX 标识授权 |
| [initramfs 构建](scripts/build-initramfs.sh) | 参考并沿用 [上游 BusyBox、USB gadget 和 DHCP 初始化](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/blob/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel/build_initramfs.sh) 的部分实现。此脚本沿用 [GPL v2](LICENSES/muyu-GPL-2.0.txt)，修改包括内置 UFS 根分区定位、双角色和首次启动报告 |
| [桌面补丁](patches/omarchy)、[升级重打脚本](scripts/apply_patches.py) 与 [软件包清单](configs/rootfs-packages.txt) | [Omarchy v4.6.1](https://github.com/omacom/omarchy/tree/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c) 及 4.6.3，David Heinemeier Hansson，[MIT](LICENSES/Omarchy-MIT.txt)。AppGrid 移植自 4.6.2rc1（4.6.3 已在上游合入），参见 [#22193](https://github.com/omacom/omarchy/pull/22193)。顶栏和 Dock 的相关讨论见 [#20623](https://github.com/omacom/omarchy/pull/20623)、[#22201](https://github.com/omacom/omarchy/pull/22201) |
| [工作区插件](desktop/plugins/muyu.workspaces)、[布局模式插件](desktop/plugins/muyu.layout-mode)、[菜单插件](desktop/plugins/muyu.menu) 与 [授权弹窗插件](desktop/plugins/muyu.polkit) | [Omarchy v4.6.1 / 4.6.3 的 Shell 插件与 OverlayWindow.qml](https://github.com/omacom/omarchy/tree/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c/shell)，David Heinemeier Hansson，[MIT](LICENSES/Omarchy-MIT.txt)。工作区插件保留数字标签、增加当前工作区点击循环和 IPC 转发；布局模式插件为新增；菜单与授权弹窗插件改为让出屏幕键盘专属区域并释放全屏指针独占，以便触屏点按虚拟键盘。 |
| [wvkbd 布局补丁](patches/wvkbd) | [wvkbd 源码与作者信息](https://github.com/jjsullivan5196/wvkbd/tree/a7a1d7fd0af0a0bb0bb5e193eb849078ad9095a6)。布局修改随 [GPL v3](LICENSES/wvkbd-GPL-3.0.txt) 提供。Sunshow 于 2026-12-22 添加横屏数字行和中英切换键 |
| [磁吸键盘 MiAuth 补丁](patches/sheng_devauth) | 构建时拉取 [map220v/sheng_devauth](https://github.com/map220v/sheng_devauth/tree/8235e2ab34894178e03e86165318b364aa57b064)，其附带的 QCBOR、`quic-teec` 与 `minkipc` 适用 [BSD 3-Clause](LICENSES/BSD-3-Clause.txt)。本地补丁将固件路径适配至 `sm8635/muyu/devauth.mbn`，仓库不附带上游归档、编译产物或 `devauth.mbn` 固件 |

## 常驻菜单与后续实验

- [常驻菜单](dualboot/native/)的独立界面、测试与模拟器按 MIT 发布。[Main.c 补丁](dualboot/native/resident/main48.patch)作用于 RAM / 04 集成后的 UniXNU，沿用前述 BSD-2-Clause-Patent 许可。[内核入口改动](dualboot/native/resident/kernel48.py)和其他内核派生部分沿用 GPL-2.0-only。实验补丁按对应目标文件的许可使用。
- [Android 第二阶段实验](dualboot/research/verified/)和[启动参数检查](dualboot/diagnostic/measurement/)依赖 [Android Verified Boot](https://android.googlesource.com/platform/external/avb/+/android-15.0.0_r1/) 和 AOSP 各组件的本地副本。原厂内核、模块、厂商程序、分区表与私有配置未随仓库分发。[回程模板](dualboot/native/resident/boot-completed.sh.in)面向 [KernelSU Next](https://github.com/KernelSU-Next/KernelSU-Next)，仓库不附带其管理器或内核模块。

## 离线实验的外部输入

- [内核诊断](dualboot/diagnostic/)使用已核对的 Linux 构建副本，启动配置解析另用内核的 `lib/bootconfig.c`。涉及 Linux 的修改沿用 [GPL-2.0-only](LICENSES/muyu-GPL-2.0.txt)。本仓库不分发原厂 GKI、厂商文件、生成的 EFI 应用或虚拟磁盘。
- [启动阶段](dualboot/research/stage/)和[挂载对照](dualboot/research/mapping/)从本地指定版本的 AOSP Android 15 r1 [system/core](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/) 与 [system/vold](https://android.googlesource.com/platform/system/vold/+/android-15.0.0_r1/) 读取参考函数。相应源文件按其文件头的 [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) 等许可使用。
- [槽位对照](dualboot/research/check_slot_consumers.py)还需 [LineageOS 高通 CAF Boot Control](https://github.com/LineageOS/android_hardware_qcom_bootctrl/tree/b79447ff6fe3fe27983b26b387215a80133da184) 的 `qti.cpp` 与 `gpt.h`，版权归 The Linux Foundation，适用各文件头的 BSD 三条款。实验脚本校验输入，在隔离目录生成临时测试程序。上述外部源码和生成的程序未随仓库分发，复建时请保留原始版权、许可及免责声明。

其他参考包括 [zeroHYH/muyu-mainline](https://github.com/zeroHYH/muyu-mainline) 的启动研究、[yzddmr6/onepluspad-2pro-mainline](https://github.com/yzddmr6/onepluspad-2pro-mainline) 的项目组织和 [Jia264519395/archlinux-muyu](https://github.com/Jia264519395/archlinux-muyu) 的设备包设计。

内核、BusyBox、厂商固件及系统镜像均未随仓库分发。自行分发构建产物前需分别核对源代码、固件和二进制的许可及相应义务。
