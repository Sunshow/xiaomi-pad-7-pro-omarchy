# 小米平板 7 Pro 的开机菜单 · RAM / 04

> 本目录记录 RAM / 04。后续版本已在测试机上实现[常驻菜单和 Android 回程](../native/)。两个版本不可混用。

在已解锁的 **muyu 8 GiB** 上，通过 Fastboot 将 UniXNU 菜单临时载入内存。默认等待 15 秒后尝试启动 Omarchy，也可用实体键返回 Fastboot。普通开机仍走[原有的 Slot B 启动路径](../../docs/kernel.md)。

**请保留原 B 槽启动镜像。** RAM / 04 倒计时后曾看到 Omarchy，但菜单和 B 槽使用同一内核，无法据此排除二次引导。[后续实验](../../docs/dualboot.md)在 #M18-C 加入复制前缓存处理，此后十次临时启动直接进入 Omarchy。本目录仍是原 RAM / 04 的构建方法，不包含后续诊断改动。

**HyperOS 入口锁定。** 菜单没有启动 Slot A 的代码，不写分区、不切槽，也不向电源芯片写入重启原因。[实机记录](../../docs/validation.md)涵盖倒计时和按键返回 Fastboot 两条路径。仓库只提供源码和测试，不提供启动镜像。

## 操作

| 目的 | 在平板上操作 |
| --- | --- |
| 尝试进入 Omarchy | 等 15 秒，或在默认项短按电源。按音量键移动高亮会停止倒计时 |
| 回到 Fastboot | 在默认项短按一次音量上，选中「重启到 Fastboot」。短按电源并松开全部按键，再按住音量下至少 1 秒。屏幕黑下去后继续按，出现 FASTBOOT 字样立即松手 |
| 取消进入 Fastboot | 确认界面短按音量上或电源。单击音量下不会确认 |
| 普通重启或关机 | 选中后短按电源两次。第二次确认之前按音量键可取消 |
| 加载失败 | 记下橙色的失败步骤、EFI 状态和 Read 结果。菜单停止自动重试，可以选择重启 |

触控需要固件提供 Absolute Pointer 协议，未在本机验证。测试时请使用实体键。若菜单完全无响应，长按电源约 10–12 秒，在黑屏或振动时松开，走现有 B 槽启动路径。不要在 Recovery 中清除数据。

## 构建范围

- `sources.lock` 每行依次为归档名、GitHub 仓库、固定提交、归档 SHA-256。上游 [uefi-sheng](https://github.com/UniXNU/uefi-sheng/tree/f8cd5789f33614fabee0901fbb512b050efbaa58) 与 [UniXNU](https://github.com/UniXNU/UniXNU/tree/24d4779e28a6536f18d42bdcb1ea5ce8f5a09009) 及依赖保留各自许可。无需下载 Device-Binaries。原创适配代码采用 MIT。
- `integrate.py` 只修改构建容器内部的源码副本，保留原文件。固件内的模块与 `volume.txt` 逐项比对。UEFI 变量位于内存。菜单通过独立协议读取按键驱动原有的 20 ms 采样结果。确认后使用普通冷重启，原厂引导程序检测用户持续按住的音量下键。
- `MuyuBoot.S` 在 64 位 ARM 入口检查大小、FAT 标志和目标区间。固件起点为 `0xB0100000`，栈为 `0xB060D000`，DXE 堆和内存盘分别从 `0xB1000000` 和 `0xC8000000` 开始。只适用于本次核过内存布局的板型。
- `pack.py` 将 #11 Image、DTB 和 `unixnu.toml` 放入只读 FAT16。保留 EFI stub 和内核内置 initramfs、内置设备树。Android v4 的内核字段包含入口、固件、FAT 和尾部 DTB。封装后逐文件回读验证。早期压缩内存盘方案在真机读取失败，`tests/decode.py` 和 `tests/mu.c` 仅用于对照历史 RAM / 02 镜像。
- `test.sh` 在隔离环境验证按键逻辑、ARM64 入口搬移与拒绝路径、菜单倒计时、确认和取消、缺内核错误、DTB 传递及 #11 执行到 `start_kernel`。虚拟机使用 QEMU 的通用 UEFI 和独立测试盘。入口测试仅将虚拟固件首指令换成自循环，便于核对内存。板级固件启动依靠真机验证。

## 在电脑上测试按键

从仓库根目录运行下列 Bash 命令。只需 C 编译器和固定版本的上游按键头文件，无需平板或内核镜像。测试用模拟寄存器检查 512 种输入组合、按键去抖、短按、长按和采样中断。

```bash
set -e
dir=work/muyu-menu-cache
mkdir -p "$dir"
read -r name repo rev digest < <(grep '^fw ' dualboot/uefi/sources.lock)
file="$dir/$name.tar.gz"
test -f "$file" || curl -fLsS --proto '=https' "https://codeload.github.com/$repo/tar.gz/$rev" -o "$file"
printf '%s  %s\n' "$digest" "$file" | shasum -a 256 -c -
tar -xOzf "$file" "uefi-sheng-$rev/Platforms/Xiaomi/shengPkg/Drivers/ShengKeyInputDxe/ShengSpmiKeys.h" > "$dir/ShengSpmiKeys.h"
cc -O2 -Wall -Werror -I"$dir" dualboot/uefi/tests/keys.c -o "$dir/keys"
"$dir/keys"
```

## 离线复建

[打包脚本](pack.py)只接受[实机 #11 的 Image 和 DTB](../../docs/validation.md)对应的 SHA-256。这两个文件没有随仓库分发。重新编译的内核即使版本相同，内嵌设备树、initramfs 或构建时间的变化也会影响摘要。完整复建需要持有匹配的输入。

使用一次性 Ubuntu 24.04 ARM64 构建容器，Python 3.12，所需工具包括 GCC、make、Clang、LLD、LLVM、NASM、uuid-dev、acpica-tools、libfdt-dev、libbrotli-dev、python3-pil、python3-yaml、fonts-noto-cjk、dosfstools、mtools、qemu-system-arm 和 qemu-efi-aarch64。

在主机的独立缓存目录下载固定源码包，下载完成后再复核摘要。已有缓存可以直接使用。

```bash
set -e
mkdir -p work/muyu-menu-cache
while read -r name repo rev digest; do
    file="work/muyu-menu-cache/$name.tar.gz"
    test -f "$file" || curl -fLsS --proto '=https' "https://codeload.github.com/$repo/tar.gz/$rev" -o "$file"
    printf '%s  %s\n' "$digest" "$file" | shasum -a 256 -c -
done <dualboot/uefi/sources.lock
```

复制本目录内容到容器 `/test`，12 个源码归档到 `/dl`，将本地 #11 的 `Image` 和 `sm8635-xiaomi-muyu.dtb` 分别复制到 `/test/Image` 和 `/test/muyu.dtb`。在空的构建环境中运行下面的命令。不要映射平板或主机块设备。

```bash
set -e
cd /test
bash prepare.sh
source /test/env.sh
cd /test
bash build.sh
python3 pack.py
bash test.sh
sha256sum muyu-menu-ram.img
```

实测 RAM / 04 镜像大小为 **66,985,984 B**，SHA-256 为 `a4c92595807f9dc6c080f0ad3fd8be1e374550d2865d74086e3ffced8d572197`。使用同一工具链和固定 FAT 时间戳已从空目录复建并逐字节核对。构建和测试命令不会触发实机重启。

[返回项目主页](../../README.md) · [上游与许可](../../NOTICE.md)
