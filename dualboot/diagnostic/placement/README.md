# #M31 在启动 Omarchy 前检查三处目标内存

> 临时实验记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

此临时版本沿用 [#M30](../shadow/) 的内核诊断和 RAM / 04 菜单。HyperOS 选项保持锁定。只会启动 Linux。没有写分区、选槽、PMIC 或 Android 启动动作。实机结果以[验证记录](../../../docs/validation.md)为准。


- [placement.h](placement.h) 先核对固定的原始地址、长度、标志、EFI 的 32 MiB 保留区和两份原始 CRC。原始 B 所在范围为 [0xb6000000, 0xb8000000)。逐一请求下表中的指定页，保持成功的请求，直到三项都返回。每项只尝试一次。
- 三块同时取得且原范围仍为保留区时，在已申请的 EfiLoaderData 页内解压已校验的原厂 GKI 样本，检查补零、原样复制 B 的内存盘和设备树，校验原件与副本。没有更改树内的地址或配置后缀。样本未注册为 EFI 应用。只调用原先 Linux 的 LoadImage 和 StartImage。
- 对已取得的每块进行清零、复读和释放。没有取到的页面不读写。Linux 解压和入口在这些步骤之后。#M31 的测试结果放在内核报告第 143 项。原厂内核样本和两份启动数据的副本都不会被执行。只有本项目的 Linux 被启动。
- [geometry31.h](geometry31.h) 在原有 DT 检查中比对 [12 份匿名参考请求](../../research/hierarchy/)。匹配时消耗一个尚未使用的项目，顺序不限。检查大小、对齐、一个允许范围、no-map、reusable 和 linux,cma-default。未比较节点名、compatible、实际分配顺序或驱动调用。第 144 项存匹配结果。第 143、144 项在 Linux 读取后与其余私有缓冲区一起清零。

| 区间，左闭右开 | 验证内容 |
|---|---|
| 0xb2000000 … 0xb42d0000 | 35,817,984 B 原厂内核样本，剩余部分全零 |
| 0xb8000000 … 0xb954e000 | 22,337,604 B 内存盘，分配到整页 |
| 0xba000000 … 0xba200000 | 2 MiB 临时区域，仅复制原始树的 980,427 B |


用 python3 -IB dualboot/diagnostic/placement/read31.py 读取单次日志的标准输入。成功的组合是 probe=00000000007fffff 和 geometry=0fff，同时仍需核对原址 DT=1 RD=1、配置分类、EFI 最终内存表和实际进入的内核。EFI 分配成功只对该时刻成立。

| probe 位 | 说明 |
|---|---|
| 0–5 | 到达、地址和布局、初始保留区、原树、原内存盘、压缩样本与尺寸 |
| 6–8 | 取得内核、内存盘和树的页，低位对应内核 |
| 9–15 | 同时取得并复核保留区、解压工作区、解压与校验、释放工作区、内存盘及树副本校验、原件复读 |
| 16–18、19–21、22 | 清零复读、释放、最终检查原始保留区 |
| 32–39、40–47、48–55 | 三个分配返回状态的低字节，0e 为 EFI_NOT_FOUND |
| 56、57 | 分配器返回意外地址或释放该地址失败 |

geometry 的低 12 位标记逐个匹配的参考项，位 12 表示至少一个未匹配。缺少条目时低位不全。即便 12 项齐全，也不能据此断言在平板上执行 Android 时没有 DMA 或动态分配冲突。


在之前的无网络、无设备、无外部挂载的 ARM64 临时容器中，复制已核实的 k30 为 k31。把 overlay_m31.py 和 geometry31.h 放到同级 src。新建 lab，复制 #M30 lab 的 Python 依赖、树、菜单、模拟面板、loader.c、unixnu.toml、ram04-m30.img 及三份虚拟输入。保留 entry_m30.py，若未生成先运行 tests30.py。加入本目录实验文件、[虚拟面板](../phases/virtual_panel.c)、[预留测试面板](../../research/preserve/reserved_panel.c)、geometry.json、已校验的原厂样本 GKI.z。GKI.z 由本机备份提取，14,774,505 B，SHA-256 94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130，不分发。下列命令从 k31 执行。entry_m31.py 仅在独立空目录运行，避免覆盖既有模拟记录。

~~~bash
set -euo pipefail
python3 -IB ../src/overlay_m31.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST

make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cp arch/arm64/boot/Image System.map .config ../lab/
cd ../lab
python3 -B compress31.py
python3 -B wrap31.py
python3 -B pack31.py
python3 -IB tests31.py
mkdir entry31
(
    cd entry31
    ln -s ../*.py ../ram04-m30.img ../ram04-m31.img ../board31.fat ../muyu.dtb .
    python3 -B entry_m31.py
)
for mode in el1 el2 a710 flip-dt flip-rd control original bad-report bad-packed inert-crc; do
    python3 -B handoff_m31.py "$mode" "v-$mode"
done
python3 -B -c 'import mixed31 as m; print(*m.CASES, sep="\\n")' |
while read -r mode; do
    python3 -B mixed31.py "$mode" < stock-parts
done
python3 -Bu blocked31.py
~~~

stock-parts 为 [#M22 实验](../ramdisk/) 使用的私有归档和固定前缀，不含真实动态配置。所有输出须使用新目录。复建取决于本机固定输入和工具版本。原始内核、镜像、厂商文件、设备记录和构建产物均不公开。进度见[验证记录](../../../docs/validation.md)。


probe=00000000007fffff，geometry=0fff，原址两项校验通过。三块均在 Linux 解压前清零并释放。Linux 随后会复用这些页，不能让尚在使用的副本跨越这一步。原厂内核在平板上只作数据。详见[验证记录](../../../docs/validation.md) §32。
