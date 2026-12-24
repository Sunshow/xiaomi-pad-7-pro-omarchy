# #M27 三处来源及独立副本检查

本轮是从 Fastboot 临时进入 Omarchy 的诊断包。仍使用 RAM / 04 的 15 秒菜单、按键返回 Fastboot 及两行报错。包内没有 Android GKI，不安装菜单，不操作分区，不持久化任何启动参数。最后实测状态以[双系统进展](../../../docs/dualboot.md)为准。

## 如何读结果

[修改脚本](overlay_m27.py)在 [#M26](../xbc/) 原有 CRC、内存覆盖、尺寸和归档检查通过后，才复制 865 B 的配置及 20 B 的尾部。Linux 对原始记录的私有副本做 XBC 解析，再用[受限语法](../../research/copy/record.h)在第二个私有缓冲区验证不同槽字母的等长记录。仅在第一份 XBC 恰为 19a11 且受限语法通过时对第二份调用 XBC。私有空间总计 1,792 B，含控制字段及对齐，输出前全部清零。没有向内核、命令行、EFI 或 Android 传递候选参数。

以下值均为十六进制，位从 0 起。[来源检测代码](sources.h)只返回类别。

| 字段 | 含义 |
|---|---|
| tree | 位 0 已检查，1 存在 /firmware/android，2 compatible 精确匹配 android,firmware，3 存在 fstab 子节点。4–14 依次为 slot_suffix、slot、mode、force_normal_boot、android_dt_dir、fstab_suffix、hardware、bootdevice、boot_devices、boot_device、super_partition。15 表示读取异常 |
| line | 位 0 已检查。1–13 依次检测 androidboot.slot、mode、force_normal_boot、android_dt_dir、fstab_suffix、hardware=、bootdevice、boot_device、super_partition、recovery 及 skip_initramfs、rdinit=、bootconfig=。前十项带 androidboot. 前缀。15 表示内部 NUL。按子串保守标记，字段值也可能触发 |
| shape | 位 0–6 为 NUL、回车、逗号、井号、分号或大括号、引号、其他未列入简单值语法的字符 |
| trial | ff 未尝试。00 符合有限语法且副本检查通过。01–0a 对应长度或地址、尾部、加和、语法、重名或层级冲突、槽位、启动模式、其他来源、缺少字段、差异不合规 |
| copy | 00000 没有第二份解析结果。19a09 表示槽位读到 A、force_normal_boot 为 0、其余已检查类别与原 19a11 对应。完整位定义见 [#M26](../xbc/) |

即使 copy=19a09，也必须独立核对 tree、line 和原始内存盘地址。虚拟机中同时提供旧 B 内存盘地址和 EFI 的 A 内存盘，原厂内核最终采用 B，见[入口优先级实验](../../research/initrd/)。#M27 不包含该实验的设备树改动。

## 复建与检查

在 [#M26](../xbc/) 的隔离构建器内复制 k26 为 k27，把上一轮生成的 entry_m26.py、handoff_m26.py、ram04-m26.img、打包及 QEMU 依赖放进单独的 test27。把 overlay_m27.py、sources.h 和 ../../research/copy/record.h 放在容器 /input/m27。其余本目录脚本放入 test27。stock-parts 仅代表本机校验过的 B 槽归档及静态前缀拼接流。原厂数据不入库，不从日志复用设备操作。

~~~bash
set -euo pipefail
cd k27
python3 -IB /input/m27/overlay_m27.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cmp .config ../k26/.config
cp .config System.map arch/arm64/boot/Image ../test27/
cd ../test27
python3 -B compress27.py
python3 -B wrap27.py
python3 -B pack_m27.py
python3 -IB tests27.py
python3 -B entry_m27.py
for mode in el1 el2 a710 flip-dt flip-rd control original bad-report bad-packed; do
    python3 -B handoff_m27.py "$mode" "v-$mode"
done
for mode in plain tree line both redirect comment quoted0 quoted1 gap broken ignored charger; do
    python3 -B mixed27.py "$mode" < stock-parts
done
~~~

[静态树测试](test_sources.c)用 libfdt 1.7.0 和[已核对的四棵合并树](../staging/references.py)。每棵的静态命令行含末尾 NUL 为 685 B。#M26 实机读到 1,437 B，二者不能替代。

~~~bash
gcc -std=gnu11 -Wall -Wextra -Werror -O1 -fsanitize=address,undefined -fno-sanitize-recover=all test_sources.c -lfdt -o test-sources
./test-sources ../test20/trees/merged{0,1,2,3}.dtb
~~~

[验证记录](../../../docs/validation.md)记录了 16 组入口及 21 组 EFI 测试。18 组到 /init，2 组返回带报错的菜单，真实板级树在通用虚拟机的 paging_init 停止。QMP 在 12 组合成输入中检查完整原始树、内存盘及暂存区。
