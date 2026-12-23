# 来源与许可

Sunshow 编写的独立工具、文档和原创配置按 [MIT](LICENSE) 发布。各上游贡献者保留其著作权。下列第三方内容和派生部分适用相应上游许可。

| 内容 | 来源与适用许可 |
| --- | --- |
| [Linux DTS 补丁](patches/linux) | [yym108 的设备树补丁集](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/tree/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel/patches) 中 `sm8635-xiaomi-muyu.dts` 标有 `SPDX-License-Identifier: BSD-3-Clause`。保留 [BSD 3-Clause](LICENSES/BSD-3-Clause.txt) |
| [临时开机菜单](dualboot/uefi/) | 构建时使用 [uefi-sheng](https://github.com/UniXNU/uefi-sheng/blob/f8cd5789f33614fabee0901fbb512b050efbaa58/LICENSE)（BSD 2-Clause，部分文件另有许可）和 [UniXNU](https://github.com/UniXNU/UniXNU/blob/24d4779e28a6536f18d42bdcb1ea5ce8f5a09009/LICENSE)（BSD-2-Clause-Patent）。[源码清单](dualboot/uefi/sources.lock)记录各依赖的仓库、提交与归档摘要。构建时修改的上游副本保留原许可，仓库不附带上游归档或生成的固件 |
| [RAM / 05 启动检查](dualboot/diagnostic/)与[合成数据测试](dualboot/research/preserve/) | 使用 [libfdt](https://github.com/devicetree-org/pylibfdt/tree/cfff805481bdea27f900c32698171286542b8d3c/libfdt) 的只读实现，保留 [BSD-2-Clause 许可与版权](dualboot/diagnostic/NOTICE.libfdt)。依赖沿用 [sources.lock](dualboot/uefi/sources.lock) |
| [Linux 入口和内核诊断](dualboot/diagnostic/native/) | Linux 侧改动按 [GPL-2.0-only](LICENSES/muyu-GPL-2.0.txt) 提供。[原生入口](dualboot/diagnostic/native/overlay_m11.py) 改编自 Linux v6.1 [efi-entry.S](https://github.com/torvalds/linux/blob/v6.1/arch/arm64/kernel/efi-entry.S)，保留 Red Hat 和 Mark Salter 的版权与署名。独立工具和测试按各自文件头的 SPDX 标识授权 |
| [initramfs 构建](scripts/build-initramfs.sh) | 参考并沿用 [上游 BusyBox、USB gadget 和 DHCP 初始化](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/blob/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel/build_initramfs.sh) 的部分实现。此脚本沿用 [GPL v2](LICENSES/muyu-GPL-2.0.txt)，修改包括内置 UFS 根分区定位、双角色和首次启动报告 |
| [桌面补丁](patches/omarchy) 与 [软件包清单](configs/rootfs-packages.txt) | [Omarchy v4.6.1](https://github.com/omacom/omarchy/tree/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c)，David Heinemeier Hansson，[MIT](LICENSES/Omarchy-MIT.txt)。AppGrid 移植自 4.6.2rc1，参见 [#22193](https://github.com/omacom/omarchy/pull/22193)。顶栏和 Dock 的相关讨论见 [#20623](https://github.com/omacom/omarchy/pull/20623)、[#22201](https://github.com/omacom/omarchy/pull/22201) |
| [工作区插件](desktop/plugins/muyu.workspaces) 与 [布局模式插件](desktop/plugins/muyu.layout-mode) | [Omarchy v4.6.1 的 Workspaces.qml](https://github.com/omacom/omarchy/blob/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c/shell/plugins/bar/widgets/Workspaces.qml)，David Heinemeier Hansson，[MIT](LICENSES/Omarchy-MIT.txt)。工作区插件为本地派生：保留数字标签、增加当前工作区点击循环和 IPC 转发；布局模式插件为新增。 |
| [wvkbd 布局补丁](patches/wvkbd) | [wvkbd 源码与作者信息](https://github.com/jjsullivan5196/wvkbd/tree/a7a1d7fd0af0a0bb0bb5e193eb849078ad9095a6)。布局修改随 [GPL v3](LICENSES/wvkbd-GPL-3.0.txt) 提供。Sunshow 于 2026-12-22 添加横屏数字行和中英切换键 |

其他参考包括 [zeroHYH/muyu-mainline](https://github.com/zeroHYH/muyu-mainline) 的启动研究、[yzddmr6/onepluspad-2pro-mainline](https://github.com/yzddmr6/onepluspad-2pro-mainline) 的项目组织和 [Jia264519395/archlinux-muyu](https://github.com/Jia264519395/archlinux-muyu) 的设备包设计。

内核、BusyBox、厂商固件及系统镜像均未随仓库分发。自行分发构建产物前需分别核对源代码、固件和二进制的许可及相应义务。
