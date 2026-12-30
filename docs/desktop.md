# 让 Omarchy 适合触屏操作

桌面基线是 Omarchy 4.6.1 / 4.6.3、Hyprland 0.57.2 和 Quickshell。各组功能可以独立评估。修改前先备份自己的用户配置和同版本的系统文件。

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

通过自己的 Omarchy 包构建流程部署这些改动，或使用下节的 Pacman 事务后钩子在升级后自动重打。系统安装位置通常在 `/usr/share/omarchy/`。Omarchy 4.6.3 已在上游合入 `02-appgrid-touch.patch`（`AppGrid.qml` 改用 `DragHandler` 与 `TapHandler`），但 `Bar.qml`、`DockWindow.qml` 与 `workspace-modes.lua` 仍需补丁。回退时恢复同版本原文件，重新加载桌面。

## 触控视差微调

手指倾斜触控时点击落点可能略偏下，可按需安装 [Novatek NT36532 校准规则](../configs/udev/rules.d/99-muyu-touch-offset.rules)（设置 `LIBINPUT_CALIBRATION_MATRIX="1 0 0 0 1 -0.010"`）：

```bash
sudo install -D -m 0644 -o root -g root \
  configs/udev/rules.d/99-muyu-touch-offset.rules \
  /etc/udev/rules.d/99-muyu-touch-offset.rules
sudo udevadm control --reload
sudo udevadm trigger --action=change --subsystem-match=input
```

若无需偏移校准，删除 `/etc/udev/rules.d/99-muyu-touch-offset.rules` 并重新执行 `udevadm control --reload && udevadm trigger --action=change --subsystem-match=input` 即可。

## 升级后自动重打桌面与闲置补丁

直接用 `omarchy-update` 或 `pacman -Syu` 升级 `omarchy`、`omarchy-settings` 后，`/usr/share/omarchy/` 与 `/usr/bin/omarchy-system-*` 会被新包还原。[结构化幂等脚本](../scripts/apply_patches.py)按代码锚点而非固定行号检查并修补 6 个目标（`Bar.qml`、`DockWindow.qml`、`workspace-modes.lua`、`omarchy-system-lock`、`omarchy-system-sleep-lock`、`idle/Service.qml`），配合 [Pacman 钩子](../configs/pacman.d/hooks/85-muyu-omarchy-patches.hook) 和[包装脚本](../scripts/muyu-omarchy-patch) 在每次包安装或升级后、官方 `90-omarchy-hyprland-reload-resume.hook` 重载前自动执行：

- 修改前自动将当前包版本的原始文件备份到 `/var/lib/muyu-omarchy/backups/<包版本>/`；
- 若未来版本上游已合入某项改动（如 4.6.3 的 `AppGrid.qml`），自动跳过；
- 若上游重构导致锚点不匹配，保留上游原文件不动并打印告警，不写入半截文件，也不中断 `pacman` 事务；
- 同时包含纯触屏未配置 PAM 锁屏时的 [300 秒闲置 DPMS 熄屏与休眠前免密放行](sleep.md#无密码锁屏时的闲置-dpms-熄屏)。

无需连接平板即可在本地运行离线单元测试：

```bash
python3 scripts/test-omarchy-patches.py
```

在平板上安装脚本与钩子并立即应用、校验：

```bash
sudo install -D -m 0755 -o root -g root \
  scripts/apply_patches.py \
  /usr/local/lib/muyu-omarchy/apply_patches.py
sudo install -D -m 0755 -o root -g root \
  scripts/muyu-omarchy-patch \
  /usr/local/sbin/muyu-omarchy-patch
sudo install -D -m 0644 -o root -g root \
  configs/pacman.d/hooks/85-muyu-omarchy-patches.hook \
  /etc/pacman.d/hooks/85-muyu-omarchy-patches.hook
sudo /usr/local/sbin/muyu-omarchy-patch
/usr/bin/python3 -I /usr/local/lib/muyu-omarchy/apply_patches.py --check
hyprctl reload
omarchy-restart-shell
```

回退时可从 `/var/lib/muyu-omarchy/backups/` 下对应版本目录拷回原文件，删除 `/etc/pacman.d/hooks/85-muyu-omarchy-patches.hook`，再执行 `hyprctl reload` 与 `omarchy-restart-shell`。

## Wayland 屏幕键盘

在平板 Linux 用户会话中运行。需要 Git、GCC、Make、pkg-config、wayland-scanner、wayland-client、xkbcommon 和 pangocairo。先查看[构建脚本](../scripts/build-wvkbd.sh)及[布局补丁](../patches/wvkbd/01-mobintl-muyu.patch)。脚本在新的 `work/wvkbd/` 内拉取并编译固定版本，不会覆盖已有源码目录。

```bash
bash scripts/build-wvkbd.sh
install -Dm755 work/wvkbd/wvkbd-mobintl "$HOME/.local/bin/wvkbd-mobintl"
install -Dm755 scripts/muyu-wvkbd-toggle "$HOME/.local/bin/muyu-wvkbd-toggle"
"$HOME/.local/bin/muyu-wvkbd-toggle"
```

横屏布局有数字行和独立的 **中/英** 键。后者模拟完整的左 Shift 轻点，原来的 ⇧ 仍用于输入大写。[切换脚本](../scripts/muyu-wvkbd-toggle)通过 `flock` 串行化并发请求，避免顶栏按钮、手势和自动弹收服务同时触发时状态反转。先在 Fcitx5 添加英文键盘和拼音，再把 [Fcitx5 片段](../desktop/fcitx5-muyu.conf) 的两个设置合并到用户配置，避免覆盖其他输入法和快捷键。重新加载 Fcitx5 后，默认英文，点中英键可切换并选择拼音候选。

## 焦点自动弹收键盘与弹窗避让

Wayland 合成器只允许单一 `zwp_input_method_v2` 客户端，`wvkbd` 自带的 `--auto` 无法与 Fcitx5 同时启用。[自动弹收守护脚本](../scripts/muyu-osk-auto)与[用户级服务](../desktop/systemd/muyu-osk-auto.service)改为轮询 Fcitx5 的焦点输入上下文（`org.fcitx.Fcitx5`），在输入框获得或失去焦点时自动调用 `muyu-wvkbd-toggle` 显示或隐藏屏幕键盘，同时保留 Fcitx5 拼音候选；按 Linux `capabilities/key` 高位字在前格式解析多字按键位图，当检测到接入具备完整字母键的实体键盘（如磁吸触点 `Xiaomi Keyboard`、USB 或蓝牙键盘）时自动收起并暂停弹出，拔下键盘且焦点仍在输入框时自动恢复弹出，且不会覆盖手动开关操作。离线测试可执行 `python3 scripts/test-osk-auto.py`。

此外，Omarchy 默认的命令菜单（`omarchy.menu`）和提权弹窗（`omarchy.polkit`）使用 `ExclusionMode.Ignore` 与全屏键盘焦点独占，打开后会遮挡屏幕键盘或拦截触摸点击。本地克隆插件 [`muyu.menu`](../desktop/plugins/muyu.menu) 与 [`muyu.polkit`](../desktop/plugins/muyu.polkit) 改为 `ExclusionMode.Auto` 并在映射后切为 `WlrKeyboardFocus.OnDemand`，让弹窗自动避让底部虚拟键盘且保持按键可点。

```bash
install -Dm755 scripts/muyu-osk-auto "$HOME/.local/bin/muyu-osk-auto"
install -Dm644 desktop/systemd/muyu-osk-auto.service "$HOME/.config/systemd/user/muyu-osk-auto.service"
for plugin in muyu.menu muyu.polkit; do
    install -d "$HOME/.config/omarchy/plugins/$plugin"
    install -m644 desktop/plugins/"$plugin"/* "$HOME/.config/omarchy/plugins/$plugin/"
done
systemctl --user daemon-reload
systemctl --user enable --now muyu-osk-auto.service
```

在 `~/.config/omarchy/shell.json` 中将 `bar.layout.left` 首项的 `omarchy.menu` 替换为 `muyu.menu`，并在顶层加入 `plugins`、`disabledPlugins` 与 `cloneSourceRestores` 配置段后执行 `omarchy-restart-shell`：

```json
{
  "plugins": [
    { "id": "muyu.polkit" }
  ],
  "disabledPlugins": [
    "omarchy.polkit",
    "omarchy.menu"
  ],
  "cloneSourceRestores": [
    "muyu.polkit",
    "muyu.menu"
  ]
}
```

两个克隆插件派生自 Omarchy 4.6.3 的对应组件，许可说明见 [NOTICE](../NOTICE.md)。卸载时执行 `systemctl --user disable --now muyu-osk-auto.service`，删除两个插件目录并从 `shell.json` 恢复 `omarchy.menu` 与 `omarchy.polkit` 即可。

## 原装磁吸键盘 MiAuth 鉴权

小米原装磁吸触控板键盘（Nanosic WN8030 + WN8012，`15d9:00a3` / `15d9:00a1`）在吸合后会向主机发起 MiAuth 挑战；若用户态未打开 `/dev/nanosic_auth` 完成响应，键盘固件会在约 8～10 分钟后停止上报按键输入，直到重新拔插或热重置 `1-004c`。

确保已从自有设备的原厂分区提取并合并 `/usr/lib/firmware/sm8635/muyu/devauth.mbn`（及兼容软链 `/usr/lib/firmware/qcom -> .`），在平板上运行[构建脚本](../scripts/build-devauth.sh)拉取固定版本的 `sheng_devauth` 并应用[路径适配补丁](../patches/sheng_devauth/01-muyu-devauth.patch)，再启用 [`muyu-kb-auth.service`](../configs/systemd/system/muyu-kb-auth.service)：

```bash
bash scripts/build-devauth.sh
sudo install -Dm755 work/sheng_devauth/xiaomi_devauth /usr/local/sbin/xiaomi_devauth
sudo install -Dm644 configs/systemd/system/muyu-kb-auth.service /etc/systemd/system/muyu-kb-auth.service
sudo systemctl daemon-reload
sudo systemctl enable --now muyu-kb-auth.service
```

若启用服务前键盘已因超时锁死，无需物理拔插，直接热重置一次 `nanosic_wn8030` 即可重新握手恢复（注意 `unbind` → `bind` 会重新注册 `/dev/nanosic_auth`，随后重启一次 `muyu-kb-auth.service`）：

```bash
echo 1-004c | sudo tee /sys/bus/i2c/drivers/nanosic_wn8030/unbind
sleep 0.5
echo 1-004c | sudo tee /sys/bus/i2c/drivers/nanosic_wn8030/bind
sudo systemctl restart muyu-kb-auth.service
journalctl -u muyu-kb-auth.service -n 15 --no-pager
```

日志打印 `Got UID and keyboard challenge!` 与 `Sent pad token to kernel driver!` 即表示 QTEE + UFS RPMB 离线令牌验证通过。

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

## 工作区布局模式

Omarchy 4.6.1 的默认 workspace 组件会在当前工作区显示布局符号，可用 `Super + L` 循环布局。这里提供一个本地克隆 `muyu.workspaces`（基于 4.6.1 的 `omarchy.workspaces`）：保留 workspace 数字，点击当前工作区数字循环布局，点击其他数字仍切换到那个工作区。另一个小插件 `muyu.layout-mode` 在当前工作区数字右侧紧挨着显示当前模式。两者通过 IPC 联动；如果只装其中一个，模式标签不会在 `Super + L`、菜单或点击切换时即时刷新。

```bash
for plugin in muyu.workspaces muyu.layout-mode; do
    install -d "$HOME/.config/omarchy/plugins/$plugin"
    install -m644 desktop/plugins/"$plugin"/* "$HOME/.config/omarchy/plugins/$plugin/"
done
```

在 `~/.config/omarchy/shell.json` 的 `bar.layout.left` 中，把 `omarchy.workspaces` 替换为 `muyu.workspaces`，并在它后面加入 `muyu.layout-mode`；不要同时保留两个 workspaces 组件。需要加入的两个对象如下（若还安装了键盘和关闭窗口按钮，把它们也合并进 `left`，保留其他组件）：

```json
[
  { "id": "muyu.workspaces" },
  { "id": "muyu.layout-mode" }
]
```

确认 JSON 有效后运行 `omarchy-restart-shell`。模式循环顺序是 Tiling（Hyprland 的 dwindle）、Floating、Scrolling；当前 Omarchy 4.6.1 / Hyprland 0.57.2 的布局切换没有 Master 模式。模式标签应放在 `bar.layout.left` 中紧邻 `muyu.workspaces` 的位置，不要放进右侧组。

`muyu.workspaces` 派生自 Omarchy 4.6.1 的 `Workspaces.qml`，来源与许可见 [NOTICE](../NOTICE.md)。升级 Omarchy 后，如果上游 `Workspaces.qml` 有改动，需要重新对照并应用数字标签、当前工作区点击循环和 IPC 转发这三处本地修改；不要直接用默认组件覆盖。卸载时删除两个插件目录，从 `shell.json` 恢复 `omarchy.workspaces`、移除 `muyu.layout-mode`，然后重启 Shell。

## 顶栏网络图标

如果自定义了 `shell.json` 的 `bar.layout.right`，请保留默认的 `{ "id": "omarchy.network" }`。缺少它时，即使 Wi-Fi 已经连接，顶栏也不会显示 Wi-Fi/Ethernet 图标和弹窗。本机曾因右侧列表缺少该项出现这种情况，补回后恢复。

[返回项目主页](../README.md)
