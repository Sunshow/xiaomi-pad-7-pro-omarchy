# #M26 用 Linux XBC 解析内存盘中的启动配置

[#M25](../modes/) 的单行检查能发现字段，不能可靠区分引号和注释。#M26 沿用同一套临时菜单和强制 Linux 命令行，只把 Linux 的 lib/bootconfig.c 链接进诊断内核。CONFIG_BOOT_CONFIG 仍关闭。镜像的 FAT 中仅有原菜单配置、压缩 Linux 的 EFI 加载程序和 Linux 设备树。HyperOS 入口锁定。

## 实机读数

2026-12-24 14:55，Fastboot 临时启动的 B 槽读数为 `args=1437 cmd=0801 cfg=4583 XBC=19a11 cmdextra=11`。设备树命令行长度包含 NUL。cmd、cfg、XBC 和 cmdextra 都是十六进制。cmd 和 cfg 仍沿用旧算法。解析得到 `force_normal_boot=0`、`slot_suffix=_b`、`hardware=qcom`，检测到 boot_devices 和 bootdevice，未找到 mode。命令行检测到 init=/init 和 bootconfig。未记录完整参数，不能据此断言冷启动的值或是否进入 Recovery。

[summary.h](summary.h) 只返回分类。位号从 0 起。

| XBC 位 | 解释 |
|---|---|
| 0–2 | force_normal_boot 的分类值 1、2 分别代表字符串 0、1 |
| 3–5 | slot_suffix 的分类值 1、2 分别代表 _a、_b |
| 6–8 | mode 的分类值 1、2、3 对应 normal、charger、recovery |
| 9、10、11 | boot_devices、boot_device、bootdevice 存在且是非空单值 |
| 12、13 | hardware、fstab_suffix 分别精确等于 qcom |
| 14 | 存在 kernel 或 init 节点 |
| 15、16 | 解析成功、已尝试解析 |

前三个字段的 0 表示未找到，4 表示其他单值，5 表示缺少单值、空值或数组。XBC 整体为 0 表示未测量，10000 表示解析失败。cmdextra 的位 0–3 依次为 init=/init、其他 init、rdinit=/init、其他 rdinit，位 4、5 表示 bootconfig 和双连字符分隔符。以上分类均不能单独决定启动 Android。

[内核修改](overlay_m26.py)要求内存表、两处原址校验和固定的 22,337,604 B 布局通过，仅复制尾部之前的 865 B。早期内核调用 xbc_init()、读取分类并释放解析空间，明确清零暂存区 880 B。不导入配置。实机未出现 /proc/bootconfig，强制命令行与生产一致。清零的直接证据来自 QEMU 的 QMP 读回，详见[验证记录](../../../docs/validation.md)。

## 隔离复建

沿用 [#M25 的隔离环境](../modes/)，从原 k25 复制 k26，原 test25 中保留生成的 entry_m25.py、handoff_m25.py、ram04-m25.img、打包依赖和虚拟机输入，拷贝到干净的 test26。把本目录的源码放进 test26，另把 overlay_m26.py 和 summary.h 放在容器的 /input/m26。stock-parts 为本机核对过的两个原厂归档与静态 205 B 前缀的拼接流。编译器、配置、时间戳和各输入摘要固定，勿借此自动部署。外部源码和镜像仅留本机。

~~~bash
set -euo pipefail
cd k26
python3 -IB /input/m26/overlay_m26.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cmp .config ../k25/.config
cp .config System.map arch/arm64/boot/Image ../test26/
cd ../test26
python3 -B compress26.py
python3 -B wrap26.py
python3 -B pack_m26.py
python3 -IB tests26.py
python3 -B entry_m26.py
for mode in el1 el2 a710 flip-dt flip-rd control original bad-report bad-packed; do
    python3 -B handoff_m26.py "$mode" "v-$mode"
done
for mode in gap quoted1 quoted0 broken ignored charger; do
    python3 -B mixed26.py "$mode" < stock-parts
done
~~~

单元测试与 GKI 读数的交叉检查见[语法对照](../../research/format/)。16 组入口和 15 组 EFI 场景均符合预期，其中 12 组到 /init。另两组损坏输入返回菜单，板级树在虚拟机按预期停在 paging_init。实测包和内核摘要见[验证记录](../../../docs/validation.md)。
