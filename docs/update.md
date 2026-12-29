# Omarchy 更新和取消都报错

> [常驻菜单](../dualboot/native/)依赖启动镜像摘要、Linux 程序和 Android 回调。普通软件更新不应更改它们。快照只涵盖相应的 Linux 子卷。保持 HyperOS OTA 冻结。

本页适用于使用本项目旧版 initramfs 的平板。Omarchy 4.6.1 顶栏中间的更新按钮会调用 `omarchy-update`。如果确认和取消都报错，先在平板的普通用户终端检查最近一次日志和目录权限。

```bash
grep -aF 'Refusing to use an unsafe Omarchy update inhibitor state path.' /tmp/omarchy-update.log
namei -l "$XDG_RUNTIME_DIR"
stat -c '%n %U:%G %a' /run /run/user "$XDG_RUNTIME_DIR" /tmp
```

旧版 initramfs 挂载 tmpfs 时没有指定模式，切换根文件系统后 `/run` 仍为 `1777`，普通用户可写。确认更新会启动防休眠，取消时退出清理也会尝试停止防休眠。[上游脚本](https://github.com/omacom/omarchy/blob/9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c/bin/omarchy-update-stay-awake)在两种情况下都会检查用户运行目录的父目录。

## 已安装的系统

若看到上面的错误，且 `/run` 为 root:root 1777，可从仓库根目录安装[开机规则](../configs/tmpfiles.d/muyu-run.conf)。小写 `z` 只调整 `/run` 本身。不要递归修改权限。若已有同名文件，先比较内容。

```bash
rule=/etc/tmpfiles.d/muyu-run.conf
if [ ! -e "$rule" ] && [ ! -L "$rule" ]; then
    sudo install -D -m 0644 -o root -g root configs/tmpfiles.d/muyu-run.conf "$rule"
fi
cmp configs/tmpfiles.d/muyu-run.conf "$rule" && sudo systemd-tmpfiles --create "$rule"
```

再次运行上面的 `stat`，确认 `/run` 和 `/run/user` 为 root:root 755，用户运行目录归本人所有且为 700，`/tmp` 为 1777。重启后也应保持这些权限。运行 `omarchy-update` 并选择 **No**，应显示 `Update cancelled`，紧接着运行 `echo "$?"` 应得到 `0`。

## 新构建

[构建脚本](../scripts/build-initramfs.sh)已在挂载 `/run` 时指定 `mode=0755`。仅更新仓库不会改变已安装内核中的 initramfs。旧镜像可继续使用上面的开机规则，无需重新刷机。

## 升级后保留触屏与闲置适配

升级 `omarchy` 和 `omarchy-settings`（例如从 4.6.1 升至 4.6.3）会覆盖 `/usr/share/omarchy/` 与 `/usr/bin/omarchy-system-*` 中的本地改动。可安装 [Pacman 事务后钩子](../configs/pacman.d/hooks/85-muyu-omarchy-patches.hook)与[结构化幂等脚本](../scripts/apply_patches.py)，在每次升级事务结束时自动备份新版本原文件并重打顶栏、Dock、标题栏及免密闲置熄屏补丁，详见[桌面配置说明](desktop.md#升级后自动重打桌面与闲置补丁)与[休眠与熄屏](sleep.md)。

[返回项目主页](../README.md) · [验证范围](validation.md)
