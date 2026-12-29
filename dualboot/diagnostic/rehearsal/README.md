# #M32 检查设备树副本和存储节点

> 临时实验记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

在 [#M31](../placement/) 的三块临时内存内，先检查原厂内核样本、原始 B 内存盘和树的副本。只有三块同时取得、原区预留仍有效且前置校验全通过，才对树副本调用 [protect_pair](../../research/reserved/protect.c)。保持 B 的配置不变，不发布副本。只将数字结果交给 Linux，擦除并释放临时内存。原厂内核没有执行入口，菜单只启动 Omarchy。


- guard 的位 0–10 对应完整 FDT、根节点两项单元宽度、reserved-memory 节点及其两项单元宽度、空 ranges、无 status、无同名保护节点、无额外保留表项、存在 chosen。位 11 和 12 分别检查父节点和范围。位 13–15 分别表示成功构造保护副本、节点和属性逐项符合预期、硬件摘要相同。位 16 表示处理完树后内存盘副本 CRC 仍相同。
- treecopy 为打包后的树长度。仅允许更改两项 initrd 地址，在 reserved-memory 下新增一个 original@b6000000 叶节点。其 reg 必须完整覆盖原始 32 MiB，另有一个空 no-map。检查节点和属性的顺序、长度和值。打包会移除原有空白。
- board 的位 0–1 表示找到 UFS 控制器和 PHY，2–3 是明确启用状态，4–5 是相容字符串，6 是父总线可用，7 是 phys 引用对应到此 PHY，8 是零参数，9 是未见 /firmware/android，10 是唯一 bootargs。这些信息来自设备树，不能证明驱动已经成功加载。
- paircopy 低两个半字节分别是起止地址的字节数，位 8–9 检查唯一，10–11 检查数值。旧 Linux 探针只对 8 字节匹配置位。下游测试中 4 字节输入能生成副本，但不满足实际入口的 8 字节条件。坏结束地址样本特意在入口之后替换树，用于验证独立扫描。
- [读取工具](read32.py) 交叉核对旧探针、内存几何、报告和启动参数。copy_and_storage_checks 只汇总副本和存储树检查。另查来源分类、启动模式、快照状态及实际设备身份。任何单项均不能据此启用 Android。

使用无网络、无挂载、无设备透传的 ARM64 隔离容器。在全新目录复制已核对的 k31 为 k32，复制 #M31 lab 的基础输入和 Python 依赖。保留 ram04-m31.img、entry_m31.py、geometry.json 及合成输入，移除新副本中待重新生成的输出。将 overlay_m32.py 放入同级 src，并将本目录其他程序放入 lab。沿用[保护实验](../../research/reserved/)的 dt-lib、zero.c、host、fixtures.py 和 references.py。将原 protect.c 复制为 layout32.inc。所有厂商样本仅留本地。构建须与固定输入摘要相符。

~~~bash
set -euo pipefail
cd k32
python3 -IB ../src/overlay_m32.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cp arch/arm64/boot/Image .config System.map ../lab/
cd ../lab
python3 -B compress32.py
bash build32.sh
gcc -std=c11 -D_GNU_SOURCE -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all -g -O1 -Wall -Wextra -Werror check32.c dt-lib/{detach,retarget}.c -lfdt -o check32
python3 -B fixtures32.py
python3 -B wrap32.py
python3 -B pack32.py
python3 -B tests32.py
mkdir entry32
(cd entry32 && ln -s ../*.py ../ram04-m31.img ../ram04-m32.img ../board32.fat ../muyu.dtb . && python3 -B entry_m32.py)
python3 -B handoff_m32.py el2 v-el2
python3 -B blocked32.py
~~~

mixed32.py 与上一版一致，仅从标准输入接收已核对的两段 B 归档与 205 字节前缀。每个标签使用独立的输出目录。模拟器只读 FAT，运行 Linux 测试入口。实际命令和本机结果见[验证记录](../../../docs/validation.md)。不要重放任何已使用的实机脚本。
