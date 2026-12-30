# Omarchy on Xiaomi Pad 7 Pro

小米平板 7 Pro（`muyu`）的 Linux 移植记录、内核补丁和触屏桌面配置。实测设备为国行 **8 GiB / 256 GB** 版本，运行 Arch Linux ARM、Omarchy 4.6.1 / 4.6.3 和 Hyprland。

[内核与启动](docs/kernel.md) · [双系统与开机菜单](docs/dualboot.md) · [启动诊断源码](dualboot/diagnostic/) · [触屏、中文输入与布局](docs/desktop.md) · [休眠与熄屏](docs/sleep.md) · [USB-C 排查](docs/usb.md) · [验证记录](docs/validation.md) · [上游与许可](NOTICE.md)

> [!WARNING]
> **实验性适配，仅提供源码。** 本项目没有通用刷机包。分区调整可能导致 Android 数据丢失，错误的内存表或启动镜像可能让设备无法启动。请保留独立备份和可用的恢复路径。不要回锁 Bootloader、改写 Slot A 或沿用其他设备的分区表。

**2026-12-29 · [MUYU / 48](dualboot/native/) 已在测试机常驻。** 拔线关机后按电源可以看到菜单，等待 15 秒进入 Omarchy。手选 HyperOS 后设备会多重启一次。Android 完成启动后，正常重启可回到菜单。日常切换无需电脑。

[使用方法与回程限制](docs/dualboot.md) · [无需平板的测试](dualboot/native/test.sh) · [实机证据](docs/validation.md)

## 真机进展

下表记录 2026-12-22 至 12-30 在一台 `24091RPADC` 上的结果。补丁以 [yym108 的主线移植](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux) 为基础。

| 部分 | 验证结果 |
| --- | --- |
| 启动 | Slot B 进入 Omarchy。Linux 根文件系统使用独立的 128 GiB Btrfs 分区和 `@` 子卷 |
| HyperOS | 原厂 A 槽 Android 15 和加密数据挂载已验证。KernelSU Next 在启动完成后恢复下次的 B，保留两槽成功位。保持 OTA 冻结 |
| 常驻菜单 | [MUYU / 48](dualboot/native/) 在 B 槽，默认 Omarchy。已验证普通重启、拔线冷启动和 Android 往返。Android 启动期间断电或检查失败时可能仍进 A |
| 早期启动实验 | [临时菜单](dualboot/diagnostic/) 直接启动 Linux 已验证。[#M45](dualboot/research/hyperos/) 直接交给 Android 时无法挂载加密数据，常驻版本改走原厂 A |
| 系统更新 | [修复 `/run` 权限](docs/update.md)后可正常取消更新与启停防休眠；已实测 `omarchy` 4.6.1 → 4.6.3 升级，并通过 [Pacman 钩子](docs/desktop.md#升级后自动重打桌面与闲置补丁)自动重打桌面与闲置补丁 |
| 显示与触控 | 3200 × 2136、120 Hz。顶栏、Dock、应用网格和窗口按钮可点，4.6.3 升级后自动恢复触控防抖，支持[触控视差微调](docs/desktop.md#触控视差微调)，触控笔已枚举 |
| 休眠与熄屏 | [插电/电池双模式休眠与后台守护](docs/sleep.md)：插电休眠自动走 DPMS 黑屏节能待机（避开 ADSP 充电遥测唤醒与 UFS 重置风暴，单击电源键 0.33 秒唤醒）；纯电池走内核 `deep` 深睡（含蓝牙解绑、暗唤醒零盲区重睡、3 次快醒熔断、10 分钟自动深睡、3% 低电安全关机与 `IdleMonitor` 防失步重布防） |
| 中文输入 | wvkbd 数字行、底边上滑、键盘上沿下滑、默认英文、独立中英切换键、Fcitx5 拼音候选、[输入框焦点自动弹收键盘及菜单/授权弹窗避让](docs/desktop.md#焦点自动弹收键盘与弹窗避让)已实测 |
| 原装磁吸键盘 | Nanosic WN8030/WN8012 键盘、多点触控板、背光与 [QTEE MiAuth 鉴权服务](docs/desktop.md#原装磁吸键盘-miauth-鉴权)已实测（解决未鉴权约 8～10 分钟自动锁死断连），吸合后自动收起并抑制软键盘 |
| 工作区布局 | 已提供当前 workspace 数字点击切换和紧邻数字右侧的模式标签；布局命令、IPC 刷新与显示已验证，触控点按待单独复测 |
| USB-C 键盘 | 插入 Aurora80 RGB 后切到主机模式，HID 键盘可打字。拔出后切回设备模式 |
| USB 3.2 Gen 1 | 双 PHY 和 SuperSpeed 已启用。**尚未用外设实测 5 Gbps 链路** |
| 网络 | #M48 冷启动后 Wi-Fi 已连接，USB SSH 正常。#11 和 #M48 偶发 m3.bin 加载失败，原因待查 |
| 仍需验证 | 切换中断后的恢复、常驻版 Fastboot 菜单项、音频、蓝牙外设、笔压、传感器、拔线长时深睡耗电、快充和长期稳定性 |

## 从哪里开始

- **研究双系统**，先看[实机结论与限制](docs/dualboot.md)。[离线实验](dualboot/research/)包含不需要镜像的槽位模型、内核识别和读屏记录测试。使用原厂内核的实验另需自备输入。
- **想修复外接键盘**，先看 [USB 角色与速率](docs/usb.md)。旧内核把 DWC3 固定成设备模式。键盘本身使用 Full-Speed，能打字和 USB 3 协商是两项独立测试。
- **已有 Omarchy 桌面**，可单独使用 [5 个触屏补丁](patches/omarchy)、[升级防覆盖钩子](docs/desktop.md#升级后自动重打桌面与闲置补丁)、[休眠唤醒与熄屏规则](docs/sleep.md) 或 [屏幕键盘、工作区布局与插件](desktop)。这部分无需改分区。
- **开发内核**，先核对 [8 GiB 内存范围、内嵌 DTB 和构建顺序](docs/kernel.md)。[补丁检查器](scripts/check-patches.py) 在临时目录里试打补丁，不修改传入的源码。

只需 Git 和 Python 3 即可试打全部桌面补丁，无需连接平板。

```bash
git clone https://github.com/Sunshow/xiaomi-pad-7-pro-omarchy.git
cd xiaomi-pad-7-pro-omarchy
git clone --depth 1 --branch v4.6.1 https://github.com/omacom/omarchy.git work/omarchy
python3 scripts/check-patches.py --omarchy work/omarchy
python3 scripts/test-omarchy-patches.py
```

## 项目边界

Slot A 保留 HyperOS，Slot B 从主线内核和内嵌设备树启动。测试机调整了 `userdata`，首次恢复 Android 时清空了安卓用户数据。正常切换无需重复清除。本机常驻菜单依赖配套的 Linux 和 Android 程序，公开版仅提供源码和离线测试，设备专用 pacman 仓库仍在规划。

仓库只包含适配代码、配置、补丁和文档。固件需从自有设备合法取得。仓库不提供解锁工具、分区写入脚本、校准文件、预编译镜像或个人操作日志。

提交问题时请注明设备版本、内存容量、内核和桌面版本、复现步骤与可重复的现象。请先移除序列号、网络信息、账号和密钥，仅附相关日志片段。

原创部分使用 [MIT](LICENSE)。第三方代码及补丁的适用许可见 [NOTICE.md](NOTICE.md)。这是个人项目，与小米及 Omarchy 官方无隶属关系。
