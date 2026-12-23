# 实机验证与复现范围

2026-12-22 至 12-23，国行 Xiaomi Pad 7 Pro，型号 `24091RPADC`，SM8635，8 GiB RAM，256 GB 存储。以下结论来自这一台设备，不外推到其他内存版本。

## 版本基线

| 组件 | 版本或提交 |
| --- | --- |
| Linux | [v7.4-rc3](https://github.com/torvalds/linux/commit/aebb7274476403040d582c61478df8f4a7bf9cd3) |
| 板级支持 | [yym108 2e57354e](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/tree/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel) 的 33 个补丁与 slim 配置，再叠加本仓库的两个 DTS 补丁和配置 |
| 桌面 | [Omarchy v4.6.1](https://github.com/omacom/omarchy/tree/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c)，Arch Linux ARM，Hyprland 0.57.2 |
| 屏幕键盘 | [wvkbd a7a1d7fd](https://github.com/jjsullivan5196/wvkbd/tree/a7a1d7fd0af0a0bb0bb5e193eb849078ad9095a6)，mobintl 横屏布局 |
| 工具链 | Ubuntu 24.04 ARM64，GCC 13.3，静态 BusyBox，原始 arm64 Image |

## 已完成的检查

- **启动**。内核 #11 通过 Android v4 boot 镜像从 Slot B 启动，Btrfs 根挂载成功，Omarchy 桌面可用。运行设备树和构建输出的 SHA-256 一致，系统与用户失败单元列表为空。
- **USB**。插入外接键盘后，xHCI 同时注册两条总线并报告 SuperSpeed 能力。Aurora80 RGB 以 Full-Speed 接入，通用 HID 驱动注册键盘，输入框打字正常。拔出后 DWC3 返回 device，ACM 和 NCM 恢复绑定。
- **网络**。重启后 Wi-Fi 自动连接，DHCP 地址变化，通过 mDNS 找到设备并验证 SSH。在 #11 上也已通过 USB NCM 与电脑建立 SSH 连接。曾遇到 WCN7850 加载 m3.bin 失败，后两次回到 #11 时 Wi-Fi 已连接，未确定复发条件。
- **桌面**。在 4.6.1 上试过触摸顶栏、应用图标、窗口关闭、屏幕键盘、数字行和拼音候选。笔设备已枚举，尚未验证完整绘画功能。
- **工作区布局**。布局切换命令、`muyu.workspaces` 到 `muyu.layout-mode` 的 IPC 刷新，以及紧邻 workspace 数字的模式标签显示已验证；当前 Omarchy 4.6.1 的布局切换为 Tiling（Hyprland 的 dwindle）、Floating 和 Scrolling。工作区数字与模式标签的真实触控点按沿用默认 `WidgetButton` 事件，尚未单独复测。
- **系统更新**使用内核 #11 和[开机权限规则](../configs/tmpfiles.d/muyu-run.conf)进行测试。重启后确认 `/run` 和 `/run/user` 均为 root:root 0755，用户运行目录保持 0700，`/tmp` 保持 1777。伪终端中运行 `omarchy-update` 选择 No 后返回 0，更新锁已释放。单独启动、停止和重复停止防休眠均成功。未安装软件包，完整升级和触屏点按更新按钮未验证。详见[更新排查](update.md)。
- **仓库复核**覆盖全部 8 个补丁，均在对应源码的临时副本上依次应用成功。修正后的 initramfs 已在构建机重建并检查，和 #11 的原始目录相比仅 `/init` 内容有变。尚未将新版 initramfs 编入内核试启动。使用 #11 的原始 Image 和 DTB 重新打包，与实机使用的未填充 boot.img 逐字节一致。公开版改用当前用户的主目录查找键盘工具。键盘、窗口按钮、工作区布局和模式标签插件，以及整套构建指南，尚未在第二台设备上验证。

## 12 月 23 日的临时开机菜单测试

在同一台 8 GiB 平板上用 Fastboot 临时加载两次 [UniXNU RAM / 04](../dualboot/uefi/)，两次使用同一份镜像。

1. 菜单显示 15 秒倒计时。用音量上选中「重启到 Fastboot」，短按电源、松手，再按住音量下。主机重新识别 Fastboot，活动槽仍为 B，剩余重试次数仍为 7。
2. 倒计时结束后看到 Omarchy 桌面。此版没有独立构建号，无法排除二次引导。确认运行内核 #11，Hyprland 和网络服务正常，系统无失败单元。复核 4 份 GPT 与 7 个启动分区的 SHA-256，结果与测试前一致。

测试没有安装常驻菜单或切换槽位。HyperOS 入口锁定，菜单触控、UEFI 下的外接键盘和实际关机均未验证。

## 两槽往返和后续诊断

- 用电脑 Fastboot 从 B 选 A，首次恢复时经原厂 Recovery 清除 Android 数据，之后进入 HyperOS 2.0.107.0 桌面。重新核对用户 0 的更新程序状态，再回到 B 槽 #11。原 Linux 根子卷和只读快照仍在。尚未验证由开机菜单直接启动 Android。
- RAM / 05 在搬移前显示 `MAP 03` 与 `CFG B`。#M6、#M7、#M8、#M9、#M11、#M13 测试返回后的新会话均识别为生产 #11。#M8 再次显示小米标志。#M13 在 A7 之后发生内核崩溃。最近三次临时测试和一次普通重启前后，UFS 启动选择、四份 GPT、两槽各六个启动镜像及 recovery_a 摘要一致。
- [#M15](../dualboot/diagnostic/native/) 仅离线验证。14 项入口测试和 6 个 QEMU 场景均符合预期。通用设备树下的三个正常组到达 /init，受控差异组报告 X0，受控异常组报告 T2 和出错指令，保留平板设备树的对照组出现预期的虚拟内存映射异常。没有据此判定实机问题已修复。
- 使用固定输入重打包 #M6 至 #M15，十份结果均与各自存档一致，已有输出和变动输入均被拒绝。识别器对 11 个构建的 2,662 组组合只接受 11 个证据齐全的新会话。详见[双系统诊断](dualboot.md)。

## 校验值

SHA-256 用于比较相同输入的产物。内核构建时间、编译器、固件、工作路径和配置都会影响二进制结果。请勿将此表当作其他设备的刷写依据。

| 文件 | SHA-256 |
| --- | --- |
| 仅含上游 33 个补丁的 DTS | `6b034ed224ce649db0d1521ad3a2765991917b3cb5a795d7bf76299c08317604` |
| 再应用本仓库 2 个补丁的 DTS | `3773efc3a19b8ea9cc15be22b0aeb569610afa6c47322e05d8dee3834a1ca8e4` |
| 实机 DTB | `66357910795f5b142fe307973620b1255ec213249c2a5c42b32c845c1de6d466` |
| 实机 #11 Image | `6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935` |
| 实机 #11 boot.img，63,516,672 字节 | `9d7de444787f2233217674dc45993dd33414e89d74e507cecf5f5bff3feaf35d` |
| RAM / 04 临时启动镜像，66,985,984 字节 | `a4c92595807f9dc6c080f0ad3fd8be1e374550d2865d74086e3ffced8d572197` |
| RAM / 05 原版，67,010,560 字节 | `a95bf2dcd01ec0462ea6a797147b226b3ee16cb54ecae59c60594f286d05de00` |
| RAM / 05 配 #M13，67,010,560 字节 | `6ec24dfe48d8cd7dafe8f3fe58e21de8bfaad3ca69a0bf09071e63a89980b731` |
| RAM / 05 配 #M15，67,010,560 字节 | `1ff13c660ee6b228a66817b39455108d63d8da24a51ee5c810a48ba553c07fb7` |

## 未完成的验证

优先测试 USB 3 存储或电脑的实际协商速率、正反插、带键盘冷启动再换接电脑、外接供电与休眠唤醒。工作区数字和模式标签的真实触控点按尚未单独复测。启动时 PMIC GLINK 出现过创建 USB 设备依赖链接失败的提示，当前角色切换通过，电源管理影响尚未排除。另有音频编解码器探测阶段的 GPIO 警告，旧内核同样出现。

[返回项目主页](../README.md) · [USB-C 检查步骤](usb.md)
