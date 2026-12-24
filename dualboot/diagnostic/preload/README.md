# #M24 测量原厂 GKI 加载时的内存需求

仅允许 Omarchy 从菜单启动。wrap24.py 在 [#M23 的加载程序](../packed/loader.c)中插入 [Probe](probe.h)。它从当前应用的只读数据段解压 GKI，校验后交给 EFI 加载。局部句柄只用于卸载，未调用原厂内核入口。此时 Linux 的解压副本仍在。按实测的内存盘长度与设备树上限同时申请两块页，随后释放。不注册 LoadFile2，不替换配置表，不改变任何启动参数。GKI 数据错误时记录结果并继续原有 Linux 路径。

## 结果解释

报告第 7 项低 32 位保留动态预留数量，高 32 位在进入程序时必须为零。每个成功步骤置一位。十六进制 3ff 代表全部完成，同一个数值不表示 Android 已启动。

| 位 | 置位条件 |
|---|---|
| 0、1 | 压缩数据和解压数据的长度与 CRC32 正确 |
| 2 | LoadImage 成功且返回句柄 |
| 3、4 | 成功分配内存盘、设备树所需的整页 |
| 5、6 | 释放设备树、内存盘页成功 |
| 7 | 卸载 GKI 成功 |
| 8、9 | 释放解压目标、解压工作区成功 |

## 离线复建

在 [#M23](../packed/) 的隔离环境中复制 k23 到同级 k24。将 overlay_m24.py 放入 /input/m24，新建 test24，复制 test23 的脚本、头文件、原始 loader.c、设备树、面板、配置、合成数据、report21.bin、ram04-m23.img 和本目录文件。GKI.z 使用[虚拟机 GKI 实验](../../research/gki/)同一份私有输入。不要带入旧的生成文件和运行目录。

~~~bash
set -e
cd k24
python3 -IB /input/m24/overlay_m24.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cmp .config ../k23/.config
cp .config System.map arch/arm64/boot/Image ../test24/
cd ../test24
python3 -B compress24.py
python3 -B wrap24.py
python3 -B pack_m24.py
python3 -IB tests24.py
python3 -B entry_m24.py
for mode in el1 el2 a710 flip-dt flip-rd control original bad-packed bad-report bad-bits corrupt-gki; do
    python3 -B handoff_m24.py "$mode" "v-$mode"
done
python3 -B mixed24.py < stock-parts
~~~

stock-parts 沿用 [#M22 的本机私有输入流](../ramdisk/)。本轮 QEMU 在损坏 GKI 时实际读到 000，Linux 仍到达 /init。损坏 Linux、预填报告位或尾部报告返回菜单。实机测得 3ff，未验证 Android 接管硬件。见[验证记录](../../../docs/validation.md)。
