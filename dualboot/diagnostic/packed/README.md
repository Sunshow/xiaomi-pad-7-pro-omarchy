# #M23 压缩 Omarchy 的 EFI 加载程序

从 [#M22](../ramdisk/) 复制隔离环境。用内嵌的压缩文件代替原始 Linux。入口先在 FAT 副本中填入报告。加载程序校验压缩和原始内容，核对空记录，只复制第 1 到 15 号字段，再让 EFI 启动 Linux。程序不访问存储。内核在原址校验通过后只报告内存盘布局和布尔值。见[验证记录](../../../docs/validation.md)。

## 离线复建

在无网络、无挂载和设备透传的 ARM64 构建容器中复制已完成的 k22 到同级 k23。把本目录的 overlay_m23.py、gap.h 放入 /input/m23。在新的 test23 目录保留 #M22 脚本和依赖、两份模拟树、两份面板、合成输入、原菜单与配置、原设备树、ram04-m22.img 和本目录源码。不要把已有的压缩文件或运行结果带入。下列路径相对于同一临时目录，输入版本和工具见 compress.py、wrap.py 和 pack_m23.py。Image 包含内核构建环境信息，使用不同输入时要独立复核所有偏移与摘要。

~~~bash
set -e
cd k23
python3 -IB /input/m23/overlay_m23.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp .config ../k22/.config
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cp .config System.map arch/arm64/boot/Image ../test23/
cd ../test23
python3 -B compress.py
python3 -B wrap.py
python3 -B pack_m23.py
python3 -IB adapt_tests.py
python3 -B entry_m23.py
for mode in el1 el2 a710 control original flip-dt flip-rd bad-packed bad-report; do
    python3 -B handoff_m23.py "$mode" "v-$mode"
done
gcc -Wall -Wextra -Werror -O2 -fsanitize=address,undefined -fno-sanitize-recover=all -o test_gap test_gap.c
./test_gap < stock-parts
python3 -B mixed23.py < stock-parts
~~~

stock-parts 是[本机私有输入流](../ramdisk/)。mixed23.py 保留最初的假设样本，间隙 1,143 B，配置 2,096 B。真机随后测得 2,374 B 和 865 B，已在 [#M24](../preload/) 的对照中采用。original 使用平板的固定内存布局，在虚拟机中预期停于 paging_init。此实验的代码与产物不加入生产更新。
