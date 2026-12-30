# 实机验证与复现范围

2026-12-22 至 12-30，国行 Xiaomi Pad 7 Pro，型号 `24091RPADC`，SM8635，8 GiB RAM，256 GB 存储。以下结论来自这一台设备，不外推到其他内存版本。

## 版本基线

| 组件 | 版本或提交 |
| --- | --- |
| Linux | [v7.4-rc3](https://github.com/torvalds/linux/commit/aebb7274476403040d582c61478df8f4a7bf9cd3) |
| 板级支持 | [yym108 2e57354e](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/tree/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel) 的 33 个补丁与 slim 配置，再叠加本仓库的两个 DTS 补丁和配置 |
| 桌面 | [Omarchy v4.6.1](https://github.com/omacom/omarchy/tree/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c) 及包升级后的 4.6.3-1，Arch Linux ARM，Hyprland 0.57.2 |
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

## 12 月 23 日的两槽往返和启动诊断

- 用电脑 Fastboot 从 B 选 A，首次恢复时经原厂 Recovery 清除 Android 数据，之后进入 HyperOS 2.0.107.0 桌面。重新核对用户 0 的更新程序状态，再回到 B 槽 #11。原 Linux 根子卷和只读快照仍在。尚未验证由开机菜单直接启动 Android。
- RAM / 05 在搬移前显示 `MAP 03` 与 `CFG B`。#M6、#M7、#M8、#M9、#M11、#M13 测试返回后的新会话均识别为生产 #11。#M8 再次显示小米标志。#M13 在 A7 之后发生内核崩溃。当日最后三次临时测试和一次普通重启前后，UFS 启动选择、四份 GPT、两槽各六个启动镜像及 recovery_a 摘要一致。
- [#M15](../dualboot/diagnostic/native/) 当日只完成离线验证。14 项入口测试和 6 个 QEMU 场景均符合预期。通用设备树下的三个正常组到达 /init，受控差异组报告 X0，受控异常组报告 T2 和出错指令，保留平板设备树的对照组出现预期的虚拟内存映射异常。没有据此判定实机问题已修复。
- 使用固定输入重打包 #M6 至 #M15，十份结果均与各自存档一致，已有输出和变动输入均被拒绝。识别器对 11 个构建的 2,662 组组合只接受 11 个证据齐全的新会话。详见[双系统诊断](dualboot.md)。

## 12 月 24 日的实机进展

- **定位差异**　#M15 和 #M16 在两处不同的 sysctl 代码中发生异常。#M17 在重定位前发现 9 个异常块。#M18 在搬移 FAT 前后分别读到 0 和 10 个异常块，进入 Linux 后的首块校验值与搬移后相同。四次最后均回到生产 #11。
- **验证直接启动**　[#M18-C](../dualboot/diagnostic/native/) 在复制前对目的区域清理并失效缓存，连续两次均为 R0000 C0000，W5 到 W9 通过。两次内核均为 #M18。#M19 移除早期探针，随后 #M20 至 #M26 逐版加入数据保护、压缩加载和参数检查。共十次进入 Omarchy，每次都核对了新的启动会话、构建版本、唯一的启动横幅和内核 notes。
- **保护原启动数据**　#M21 根据 #M20 的测量调整 32 MiB 保留区，两份原始数据在菜单前后校验一致。#M23 从压缩的 Linux 内核启动。#M24 试分配并在 EFI 加载和卸载原厂 GKI，实测标志 `3ff`。没有运行 Android。#M25 的读数不能判定强制正常启动字段的值。#M26 在原始配置的副本上解析出 `XBC=19a11`，其中槽为 B，`force_normal_boot=0`。未将配置导入 Linux。
- **最后一次启动后**　#M26 的 8 核在线，Hyprland 和 Wi-Fi 正常，系统失败单元和 Btrfs 五项错误计数均为 0。仍有显示 SMMU、UFS MCQ 和初始控制台提示。UFS 启动选择为 B，四份 GPT、两槽各六个启动分区及 recovery_a 的读回摘要与基线一致。A、B 均标记成功，计数分别为 6、4。生产镜像保持 #11。

## 12 月 25 至 29 日的菜单与原厂引导实验

| 阶段 | 实测与限制 |
| --- | --- |
| #M27 至 #M36 | 复核 B 后缀、原始内存盘、设备树、内存范围、显示区域和机型信息。连同之前的十次和 #M40 默认分支，共 21 次确认是菜单对应的 Linux 内核 |
| RAM / 37 至 39 | 先看到无盘程序的 A 37。首次读盘显示 411，补上时钟依赖后 30 个样本页符合预期 |
| RAM / 40 至 44 | 完成 8 个逻辑系统卷的只读挂载、回程检查、3 个固件卷检查和启动参数对照。RAM / 43 发现缺少三项签名元数据，RAM / 44 核对补齐后的三项输入 |
| RAM / 45 | Android 第二阶段无法挂载加密数据。对照启动原厂 A 后能挂载，未再次清除数据。详见[实机记录](../dualboot/research/hyperos/) |
| RAM / 47 | 修正临时环境中缺少的工具后，从临时菜单转到原厂 A。Android 启动完成后自动准备下次 B，重启回 #11 |

## 12 月 29 日的 MUYU / 48 常驻验证

1. 两个分支先在内存中试过。备份旧 `boot_b` 后写入 96 MiB 常驻版并全量回读。对比两槽各六个启动镜像及 `recovery_a`，仅 `boot_b` 改变。没有改写 A 槽启动镜像。
2. 由常驻菜单选 HyperOS，经原厂 A 启动，核对了加密数据、8 个系统挂载、SELinux 强制模式和用户 0 的更新程序冻结。实际运行 A，回程完成后 UFS 与两组主备 GPT 指向下次 B，两槽成功位均保留。电脑通过 ADB 请求普通重启，未发临时镜像或代为选槽，随后回到 #M48。
3. 接电脑关机后自动开机。第二次拔线并切到电池供电后关机，保持黑屏。单按电源开机看到菜单，默认进入 Omarchy 后再接回电脑。核实 #M48 新会话、桌面、8 核、Wi-Fi、USB SSH 和快照，失败单元与 Btrfs 五项错误均为 0。
4. 核对了六次不同的 Linux 会话。UFS、四份 GPT 和 13 份镜像的最终读数都与安装后参照一致。两次启动中 Wi-Fi 驱动读取 `m3.bin` 返回 `-2`，文件摘要与初始内存盘中一致。普通重启或拔线冷启动后恢复，根因未确定。

未测试切换中途断电、常驻版本的 Fastboot 菜单项或在真机恢复 #11。拔线冷启动验证的是默认 Omarchy，未单独验证从 Android 关机后的冷启动。

## 12 月 29 日的 Omarchy 4.6.3 防覆盖与休眠唤醒验证

1. 实机将 `omarchy` 与 `omarchy-settings` 从 `4.6.1-1` 升至 `4.6.3-1` 后确认：上游 `4.6.3` 已合入 `AppGrid.qml` 触控修复，但 `Bar.qml`、`DockWindow.qml` 与 `workspace-modes.lua` 被还原为默认拖动阈值。部署[结构化幂等脚本](../scripts/apply_patches.py)、[包装脚本](../scripts/muyu-omarchy-patch)与 [Pacman 钩子](../configs/pacman.d/hooks/85-muyu-omarchy-patches.hook)后，6 个目标全部修补并生成 `/var/lib/muyu-omarchy/backups/` 版本备份；二次运行与 `--check` 返回 `changed=0 already_ok=6 warnings=0`，重载 Hyprland 与 `omarchy-shell` 后日志无新增 QML 错误。[离线单元测试](../scripts/test-omarchy-patches.py)验证了幂等性、版本备份和锚点不匹配时的原文件保护。
2. 针对拔线 `deep` 休眠约 7 分半后自动唤醒的日志，对照 SM8635 `qcom,pdc-ranges` 与 `/proc/interrupts` 定位到 `c228000/c229000/c22a000.thermal-sensor`（PDC 26–28）降温触发唤醒，同时 `0000:00:00.0`、`mhi0` 和 `qcom-battmgr-bat` 默认开启了 `wakeup`。应用 [udev 唤醒规则](../configs/udev/rules.d/99-muyu-wakeup.rules)并触发后，实机核对上述节点 `power/wakeup` 均为 `disabled`，电源键、RTC、`gpio-keys` 和 USB 供电保持 `enabled`。
3. 针对第二次挂起出现的 `888000.serial`（`qcom_geni_serial`）`irq 171: nobody cared` 导致 `hci0` 失效问题，启用 [`muyu-bt-sleep.service`](../configs/systemd/system/muyu-bt-sleep.service)，实机执行 `pre` 解绑与 `post` 重绑后控制器重新加载蓝牙固件并恢复在线。
4. 针对未配置 PAM 密码锁屏时 300 秒闲置杀掉屏保退回亮屏桌面的问题，实机验证 `omarchy-system-lock` 将 DSI-1 `dpmsStatus` 从 `true` 切为 `false`，`omarchy-system-wake` 恢复为 `true`，`omarchy-system-sleep-lock` 返回 `0`，系统与用户级 `systemctl --failed` 均为 0。详见[休眠与熄屏](sleep.md)。

## 12 月 30 日的插电待机、暗唤醒防丢键与屏幕键盘联动验证

1. **插电息屏待机（Charging Standby）**：针对外部 USB 供电在线时 ADSP `PMIC_GLINK` 每 4～8 秒经 `IRQF_NO_SUSPEND` 的 `glink-smem` 唤醒内核并引发 `1d84000.ufshc` `hibern8_exit` 重置风暴的问题，部署更新后的 [`muyu-bt-sleep`](../scripts/muyu-bt-sleep)、[`20-muyu-suspend.conf`](../configs/systemd/system/systemd-suspend.service.d/20-muyu-suspend.conf)、[`10-muyu-wait-logind.conf`](../configs/systemd/user/omarchy-sleep-lock.service.d/10-muyu-wait-logind.conf) 与 [`muyu-power-guard`](../scripts/muyu-power-guard)。实机插着 USB 线点选休眠并连续静置 **59 分 20 秒**：双路背光保持 `bl_power=4`、内核 `PM: suspend entry` 为 0 次、0 条 UFS 重置或 `Failed to inhibit` 报错，5V 慢充下电量由 33% 升至 37%；短按一次电源键后 **0.33 秒**点亮屏幕并唤醒 NT36532 触控，自动恢复原性能档与 GPU `1 GHz`。
2. **暗唤醒重睡、快醒熔断与零日志噪音轮询**：实机模拟电池模式下连续后台唤醒与 3 次 `<45s` 快速后台唤醒：单次暗唤醒期间双路背光保持 `bl_power=4` 并自动重入 `PM: suspend entry (deep)`；连续 3 次快醒后触发熔断停在黑屏 `power-saver` 待机并恢复蓝牙 `hci0`；`muyu-power-guard` 改用 Hyprland UNIX 套接字直连查询 `dpmsStatus` 并以 `setpriv` 替代 `runuser` 后，后台轮询期间系统日志新增会话记录为 **0 条**；`omarchy-shell idle rearm` IPC 与 [4 项离线补丁单元测试](../scripts/test-omarchy-patches.py)均通过。
3. **屏幕键盘焦点联动、弹窗避让与原装磁吸键盘 MiAuth 鉴权**：实机启用 [`muyu-osk-auto`](../scripts/muyu-osk-auto)（含 [8 项离线单元测试](../scripts/test-osk-auto.py)，覆盖 `Xiaomi Keyboard` 磁吸键盘 10 字 `capabilities/key` 高位在前位图解析与插拔防抖）、[触控视差校准规则](../configs/udev/rules.d/99-muyu-touch-offset.rules)、克隆插件 [`muyu.menu`](../desktop/plugins/muyu.menu) 与 [`muyu.polkit`](../desktop/plugins/muyu.polkit)，以及基于 [`build-devauth.sh`](../scripts/build-devauth.sh) 编译的 [`muyu-kb-auth.service`](../configs/systemd/system/muyu-kb-auth.service) 后：无外接键盘时输入框获焦自动弹出 `wvkbd-mobintl`、打开命令菜单和 Polkit 授权框时虚拟键盘不被遮挡；吸合磁吸键盘后 `xiaomi_devauth` 经 `/dev/tee0`（`devauth.mbn` + `UFS_RPMB`）完成 `Sent pad token to kernel driver!` 鉴权（消除约 8～10 分钟未鉴权自动断连），同时 `muyu-osk-auto` 自动收起并抑制软键盘弹出。纯电池拔线状态下的多小时深睡耗电仍在继续实测。

## 本次公开版离线测试

[测试入口](../dualboot/native/test.sh)覆盖 5,606 个合成事务场景、两代镜像策略、启动参数、2,304 组错误排版和 35 项 Python 单元测试。识别器用 33 个已知标识检查 71,874 种合成组合。私有数据下的 7,974 个事务场景使用不同的页内容，部分写入测试数量随差异字节数变化。本次整理未重跑全部 QEMU 与平板测试。

## 12 月 24 日的离线验证范围

| 对象 | 检查与限制 |
| --- | --- |
| [会话和槽位模型](../dualboot/research/)及[读屏检查](../dualboot/diagnostic/native/test_read_m15.py) | 23 项 Python 单元测试通过。对 23 个内核构建的 24,334 种合成组合，只接受 23 种证据一致的新会话。#M18 和 #M18-C 共用一个构建标识 |
| [#M27](../dualboot/diagnostic/shadow/) | 16 组入口和 21 组 EFI 对照符合预期。EFI 中 18 组到 `/init`，2 组报错返回菜单，1 组保留平板树后在通用虚拟机的 `paging_init` 停止。12 组还逐字节检查两份原始数据和暂存区清零。12 月 25 日已补实测 |
| [启动规则](../dualboot/research/stage/)和[挂载](../dualboot/research/mapping/) | 12 组第一阶段、5 组菜单对照。9 组映射及两阶段选槽、各 9 组快照和检查点判断。只模拟分区选择与写入请求 |
| [内存盘选取](../dualboot/research/initrd/) | 17 组中 6 组用 A，3 组用 B，6 组未执行 GKI，另 2 组刻意复现 VFS 崩溃。需外部复位的用例不能算作自动恢复 |
| [原厂内核与内存表](../dualboot/research/memory/) | 3 组 EFI 和 4 组 ARM64 原生入口均使用测试 PID 1，QMP 外部复位后默认进入 Linux。另 6 组在退出启动服务前返回菜单，再手选 Linux。均未执行小米系统服务 |

整理源码时重编并检查了 32 组树副本、56 组树变更、13 个命令行字段、20 组启动模式和 321 条启动配置样本。重新生成两组内存盘和 13 组内存实验的脚本、测试程序源码、虚拟设备树及 EFI 应用，均与实验存档逐字节相同。复核已有的两批虚拟机输出，未重新执行整套虚拟机实验。上述结果不覆盖真实冷启动、厂商写表和跨系统自动返回菜单。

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
| RAM / 05 配 #M16，67,010,560 字节 | `9e964fac79c3f41f48d75636462a8c8f4a65a404b19fa1383638bc32ae5edcd4` |
| RAM / 05 配 #M17，67,010,560 字节 | `eb909d638f1ec251ae0e8a0c10d8a93bf2ceceeedef97ddcf99ba4464ac706ee` |
| RAM / 05 配 #M18，67,010,560 字节 | `2520d6d9e11fd89a12125fbef5fe515f5be03b063b28b967c478b9627c6d7f73` |
| RAM / 05 配 #M18-C，67,010,560 字节 | `984c1145bf45bef6ba8473e540d1fa08db0090dfddb2d32e4744aa8db6d2af9b` |
| RAM / 04 配 #M19，67,010,560 字节 | `d7b3cb8957e23e244901bacbb190987e769e91e1770c59eba82a32775f7d4948` |
| RAM / 04 配 #M20，67,018,752 字节 | `a13d50ef048a3e704041f1c4194e78d26ad0512daaad0ca6fde92ea55c58b906` |
| RAM / 04 配 #M21，67,018,752 字节 | `92d5b0698c2acf941ba89019c68f2ec11835f3ccc08163dbecbedbf0c611b8ec` |
| RAM / 04 配 #M22，67,018,752 字节 | `9208fad3b686998d47380f0af4d14bc4a68d7696705ff5b4eee0226c543afd1a` |
| RAM / 04 配 #M23，67,018,752 字节 | `14b1994c7a9ae9210373ed2296f961cbde31af8878058349ffc6b947c6c2020e` |
| RAM / 04 配 #M24，67,018,752 字节 | `a07379973ae71075fdd041d19bee2da770fcb893bcd71256279402c368f807e1` |
| RAM / 04 配 #M25，67,018,752 字节 | `f89f645de2e2660408f9d7f8b4b9a5730e8e965d1078cfab0087016c265c5c01` |
| RAM / 04 配 #M26，67,018,752 字节 | `d05b400ee26428b058886bd110e76365d06ab522aea5d9d93f289fad44f4b22b` |
| RAM / 04 配 #M27，67,018,752 字节 | `75bb44db5552a9dc1def14cd8204009cffc569259d1e343857b2ba52a5d6d8c9` |
| 原 #11 整分区，100,663,296 字节 | `1cc350c0ea3101738507cd6f99f9b56f645751faf741727192eeabefdd61b471` |
| #M48 Linux Image，61,215,232 字节 | `7336586a5f447f6b083b375dff8432c2edddc9cbde179f58a0ffcbb7c4cd859a` |
| #M48 临时包，67,018,752 字节 | `8dacb4e613fde6772784f0825d78fb3112c7029251380a187950b422fbfa27e1` |
| #M48 整分区，100,663,296 字节 | `6d1d1117a283417fba4f4a8c270339bcf4bc1587232b28939c099e61e0c65ef4` |

## 未完成的验证

优先测试 USB 3 存储或电脑的实际协商速率、正反插、带键盘冷启动再换接电脑、外接供电与休眠唤醒。工作区数字和模式标签的真实触控点按尚未单独复测。启动时 PMIC GLINK 出现过创建 USB 设备依赖链接失败的提示，当前角色切换通过，电源管理影响尚未排除。另有音频编解码器探测阶段的 GPIO 警告，旧内核同样出现。

[返回项目主页](../README.md) · [USB-C 检查步骤](usb.md)
