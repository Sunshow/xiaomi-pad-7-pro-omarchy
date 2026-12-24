# #M22 检查原厂内存盘

从 [#M21](../inplace/) 的隔离环境复制出同级 k22、test22。内核输入为 k21 完成后的工作树。在 test22 中保留 #M21 的模拟依赖、菜单和镜像，使用新建目录存放各次输出。把本目录源码、上一级实验的 measure.h 放入 test22，在 /input/m22 放入 overlay_m22.py 和 parts.h。

~~~bash
cd k22
python3 -IB /input/m22/overlay_m22.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cmp .config ../k21/.config
cp arch/arm64/boot/Image System.map .config ../test22/
cd ../test22
python3 -B pack_m22.py
python3 -IB adapt_tests.py
python3 -B entry_m22.py
for mode in el1 el2 a710 flip-dt flip-rd control original; do
    python3 -B handoff_m22.py "$mode" "v-$mode"
done
gcc -Wall -Wextra -Werror -O2 -fsanitize=address,undefined -fno-sanitize-recover=all -o check_parts test_parts.c
./check_parts < stock-parts
python3 -B mixed.py < stock-parts
~~~

`stock-parts` 表示本机已有的三段原始字节按顺序拼接的输入流。厂商内存盘 20,026,575 B、未打补丁的通用内存盘 2,307,770 B、静态配置前 205 B。只在本机提供，不分发。混合实验仅把两段内存盘作为比较对象。QEMU 启动本项目的 Linux，未执行其中的程序。

校验顺序为地址和长度、EFI 最终内存表、两份原址 CRC32、尾部长度与加和、固定区间 CRC32、两个单行字段。只有 `trailer`、`vendor`、`stock`、`prefix`、`slotB`、`normal`、`exact` 七个判定。CRC 仅用于比较，不能证明来源。读数及解释见[验证记录](../../../docs/validation.md)与[验证记录](../../../docs/validation.md)。
