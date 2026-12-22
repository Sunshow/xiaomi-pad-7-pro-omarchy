# 让 Omarchy 适合触屏操作

桌面基线是 Omarchy 4.6.1、Hyprland 0.57.2 和 Quickshell。三组功能可以独立评估。修改前先备份自己的用户配置和同版本的系统文件。

## 触屏点击与拖动

顶栏和 Dock 原先会把手指轻点时的微小移动识别为拖动，松手后点击被吞掉。[补丁](../patches/omarchy) 的目标路径相对于 Omarchy 源码根目录。

| 顺序 | 改动 |
| --- | --- |
| 01 | 顶栏保留触摸点击，阻止合成鼠标事件拖动整条顶栏或重排组件 |
| 02 | 应用网格用 TapHandler 处理点击，触摸拖动交给滚动区域 |
| 03、04 | Dock 先调整拖动阈值，再区分触摸与鼠标拖动。两份补丁按此顺序应用 |
| 05 | 标题栏高度从 30 调到 36，按钮从 20 调到 28，扩大触摸目标 |

在独立的 4.6.1 源码副本上检查与应用，避免直接覆盖运行中的桌面。

```bash
set -e
python3 scripts/check-patches.py --omarchy work/omarchy
for patch in "$PWD"/patches/omarchy/*.patch; do
    git -C work/omarchy apply "$patch"
done
git -C work/omarchy diff --stat
```

通过自己的 Omarchy 包构建流程部署这些改动。系统安装位置通常在 `/usr/share/omarchy/`。新版 AppGrid 可能已有同类修复，每次升级先比较再决定保留哪些补丁。回退时恢复同版本原文件，重新加载桌面。

## Wayland 屏幕键盘

在平板 Linux 用户会话中运行。需要 Git、GCC、Make、pkg-config、wayland-scanner、wayland-client、xkbcommon 和 pangocairo。先查看[构建脚本](../scripts/build-wvkbd.sh)及[布局补丁](../patches/wvkbd/01-mobintl-muyu.patch)。脚本在新的 `work/wvkbd/` 内拉取并编译固定版本，不会覆盖已有源码目录。

```bash
bash scripts/build-wvkbd.sh
install -Dm755 work/wvkbd/wvkbd-mobintl "$HOME/.local/bin/wvkbd-mobintl"
install -Dm755 scripts/muyu-wvkbd-toggle "$HOME/.local/bin/muyu-wvkbd-toggle"
"$HOME/.local/bin/muyu-wvkbd-toggle"
```

横屏布局有数字行和独立的 **中/英** 键。后者模拟完整的左 Shift 轻点，原来的 ⇧ 仍用于输入大写。先在 Fcitx5 添加英文键盘和拼音，再把 [Fcitx5 片段](../desktop/fcitx5-muyu.conf) 的两个设置合并到用户配置，避免覆盖其他输入法和快捷键。重新加载 Fcitx5 后，默认英文，点中英键可切换并选择拼音候选。

## 可选的手势和顶栏按钮

手势依赖 Quickshell、用户级 systemd 和已导入的 Wayland 会话环境。以下操作会安装用户级文件，若已存在同名文件请先备份。

```bash
install -Dm644 desktop/quickshell/muyu-gesture/shell.qml "$HOME/.config/quickshell/muyu-gesture/shell.qml"
install -Dm644 desktop/systemd/muyu-kbd-gesture.service "$HOME/.config/systemd/user/muyu-kbd-gesture.service"
systemctl --user daemon-reload
systemctl --user enable --now muyu-kbd-gesture.service
for plugin in muyu.keyboard muyu.window-close; do
    install -d "$HOME/.config/omarchy/plugins/$plugin"
    install -m644 desktop/plugins/"$plugin"/* "$HOME/.config/omarchy/plugins/$plugin/"
done
```

在 `~/.config/omarchy/shell.json` 已有的 `bar.layout.left` 数组中加入下列两个对象，保留其他组件。确认 JSON 有效后运行 `omarchy-restart-shell`。

```json
[
  { "id": "muyu.keyboard" },
  { "id": "muyu.window-close" }
]
```

从屏幕底边向上滑显示键盘，从键盘上沿中央向下滑隐藏。键盘顶栏按钮使用当前用户的主目录。✕ 按钮会关闭当前焦点窗口。测试时请先保存工作。卸载时移除这两个组件的配置项，执行 `systemctl --user disable --now muyu-kbd-gesture.service`，再恢复原文件并重载桌面。

[返回项目主页](../README.md)
