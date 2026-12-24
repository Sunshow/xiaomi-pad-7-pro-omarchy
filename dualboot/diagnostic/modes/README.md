# #M25 在 Linux 交接时读取原始启动模式标志

沿用 [#M24](../preload/) 的板级固件和菜单。恢复使用 [#M23](../packed/) 的加载程序，镜像只包含压缩 Linux。入口不改任何参数。EFI 退出时先核对内存表和原址校验，再用 libfdt 找 /chosen/bootargs。内存盘只检查校验通过且没有尾部填充的启动配置。报告不包含原始文本。

args 为设备树属性长度，含最后一个 NUL。cmd 和 cfg 是分别统计的十六进制位掩码。**0 表示没有测量结果**。仅支持常用的单行格式，不按此表判断能否引导 Android。未出现某位也不能证明对应的系统属性不存在。

| 位 | 有这一位时的含义 |
|---|---|
| 0001 | 进入字段读取函数 |
| 0002、0004 | 出现 force_normal_boot、值为 1 |
| 0008 | 出现 androidboot.mode |
| 0010、0020、0040 | 模式值分别为 normal、charger、recovery |
| 0080、0100 | 出现 bootdevice、boot_devices |
| 0200、0400 | 出现 android_dt_dir、slot_suffix |
| 0800、1000、2000 | 出现 init 或 rdinit、root、skip_initramfs 或 recovery |
| 4000、8000 | 发现部分不支持的语法、同类字段重复 |

## 这台平板的临时启动读数

2026-12-24 的 #M25 直接进入 Omarchy。实测 args=1437 cmd=0801 cfg=4583，另有 slotB=1 normal=0。检测到强制正常启动字段，但数值未确定。0x4000 是整份配置的标志，可能来自无关行。[虚拟机反例](../../research/format/)说明同样的标志可以对应不同的 Android 判断。见[验证记录](../../../docs/validation.md)。

## 隔离复建

复制已完成的 k24 到 k25。把 overlay_m25.py、flags.h、read.h 放入 /input/m25。在全新 test25 目录保留 test24 中的测试依赖与 ram04-m24.img、本目录源码和 #M23 的 loader.c，不复制 GKI.z。使用 #M24 同一版本的隔离 ARM64 环境及本机已有的 stock-parts 输入流。

~~~bash
set -e
cd k25
python3 -IB /input/m25/overlay_m25.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cmp .config ../k24/.config
cp .config System.map arch/arm64/boot/Image ../test25/
cd ../test25
gcc -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all test_flags.c -o test_flags
./test_flags
python3 -B compress25.py
python3 -B wrap25.py
python3 -B pack_m25.py
python3 -IB tests25.py
python3 -B entry_m25.py
for mode in el1 el2 a710 flip-dt flip-rd original control bad-report bad-packed; do
    python3 -B handoff_m25.py "$mode" "v-$mode"
done
python3 -B mixed25.py < stock-parts
python3 -B charger.py
~~~

simulate.py 默认在尾部加三个 NUL。该样本应读到内存盘尾部校验有效、cfg=0000。mixed25.py 使用实测布局，配置由静态前缀和模拟 B 后缀构成，期望 cfg=0401。charger.py 只用合成数据，分别在命令行与配置放入存储设备字段，期望 cmd=00a9、cfg=0501。见[验证记录](../../../docs/validation.md)。
