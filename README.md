# Omarchy on Xiaomi Pad 7 Pro

小米平板 7 Pro（`muyu`）的 Linux 移植记录、内核补丁和触屏桌面配置。实测设备为国行 **8 GiB / 256 GB** 版本，运行 Arch Linux ARM、Omarchy 4.6.1 和 Hyprland。

[内核与启动](docs/kernel.md) · [双系统与开机菜单](docs/dualboot.md) · [启动诊断源码](dualboot/diagnostic/) · [触屏、中文输入与布局](docs/desktop.md) · [USB-C 排查](docs/usb.md) · [验证记录](docs/validation.md) · [上游与许可](NOTICE.md)

> [!WARNING]
> **实验性适配，仅提供源码。** 本项目没有通用刷机包。分区调整可能导致 Android 数据丢失，错误的内存表或启动镜像可能让设备无法启动。请保留独立备份和可用的恢复路径。不要回锁 Bootloader、改写 Slot A 或沿用其他设备的分区表。

**双系统进展**　电脑 Fastboot 已实测从 Omarchy 切到 HyperOS 再切回。普通开机仍直接启动 B 槽 Omarchy。12 月 24 日，临时菜单连续十次直接启动 Omarchy。**菜单尚未常驻，平板上的 HyperOS 选项仍锁定。**

## 真机进展

下表记录 2026-12-22 至 12-24 在一台 `24091RPADC` 上的结果。补丁以 [yym108 的主线移植](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux) 为基础。

| 部分 | 验证结果 |
| --- | --- |
| 启动 | Slot B 进入 Omarchy。Linux 根文件系统使用独立的 128 GiB Btrfs 分区和 `@` 子卷 |
| HyperOS | A 槽 Android 15 已重新初始化到桌面。实测通过电脑 Fastboot 完成 B → A → B，保留原 Linux 分区 |
| 临时开机菜单 | [原 RAM / 04](dualboot/uefi/) 实测 15 秒倒计时和按键回 Fastboot。[#M18-C](dualboot/diagnostic/native/) 两次、#M19 至 #M26 各一次直接进入 Omarchy，均核对了实际运行的内核 |
| Android 启动研究 | #M24 在平板上加载后卸载了原厂内核，未执行它。[#M26](dualboot/diagnostic/xbc/) 读到 B 槽启动配置。[#M27](dualboot/diagnostic/shadow/) 仅通过离线测试 |
| 系统更新 | [修复 `/run` 权限](docs/update.md)后，重启实测可正常取消更新，防休眠启停通过。完整升级未验证 |
| 显示与触控 | 3200 × 2136、120 Hz。顶栏、Dock、应用网格和窗口按钮可点，触控笔已枚举 |
| 中文输入 | wvkbd 数字行、底边上滑、键盘上沿下滑、默认英文、独立中英切换键和 Fcitx5 拼音候选已实测 |
| 工作区布局 | 已提供当前 workspace 数字点击切换和紧邻数字右侧的模式标签；布局命令、IPC 刷新与显示已验证，触控点按待单独复测 |
| USB-C 键盘 | 插入 Aurora80 RGB 后切到主机模式，HID 键盘可打字。拔出后切回设备模式 |
| USB 3.2 Gen 1 | 双 PHY 和 SuperSpeed 已启用。**尚未用外设实测 5 Gbps 链路** |
| 网络 | 内核 #11 上 Wi-Fi 和 USB NCM 的 SSH 连接均已验证。Wi-Fi 曾在启动时未能注册，后续已恢复，原因待查 |
| 仍需验证 | 从菜单启动 HyperOS 及重启后返回菜单、音频、蓝牙外设、笔压、传感器、休眠唤醒、快充和长期稳定性 |

## 从哪里开始

- **研究双系统**，先看[实机结论与限制](docs/dualboot.md)。[离线实验](dualboot/research/)包含不需要镜像的槽位模型、内核识别和读屏记录测试。使用原厂内核的实验另需自备输入。
- **想修复外接键盘**，先看 [USB 角色与速率](docs/usb.md)。旧内核把 DWC3 固定成设备模式。键盘本身使用 Full-Speed，能打字和 USB 3 协商是两项独立测试。
- **已有 Omarchy 桌面**，可单独使用 [5 个触屏补丁](patches/omarchy) 或 [屏幕键盘、工作区布局与插件](desktop)。这部分无需改分区。
- **开发内核**，先核对 [8 GiB 内存范围、内嵌 DTB 和构建顺序](docs/kernel.md)。[补丁检查器](scripts/check-patches.py) 在临时目录里试打补丁，不修改传入的源码。

只需 Git 和 Python 3 即可试打全部桌面补丁，无需连接平板。

```bash
git clone https://github.com/Sunshow/xiaomi-pad-7-pro-omarchy.git
cd xiaomi-pad-7-pro-omarchy
git clone --depth 1 --branch v4.6.1 https://github.com/omacom/omarchy.git work/omarchy
python3 scripts/check-patches.py --omarchy work/omarchy
```

## 项目边界

Slot A 保留 HyperOS，Slot B 从主线内核和内嵌设备树启动。测试机调整了 `userdata`，首次恢复 Android 时清空了安卓用户数据。正常切换无需重复清除。无需电脑的开机选择和设备专用 pacman 仓库仍在研究。

仓库只包含适配代码、配置、补丁和文档。固件需从自有设备合法取得。仓库不提供解锁工具、分区写入脚本、校准文件、预编译镜像或个人操作日志。

提交问题时请注明设备版本、内存容量、内核和桌面版本、复现步骤与可重复的现象。请先移除序列号、网络信息、账号和密钥，仅附相关日志片段。

原创部分使用 [MIT](LICENSE)。第三方代码及补丁的适用许可见 [NOTICE.md](NOTICE.md)。这是个人项目，与小米及 Omarchy 官方无隶属关系。
