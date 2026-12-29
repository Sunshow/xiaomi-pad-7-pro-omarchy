# 启动配置中的父子键、挂载表与动态内存

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

本目录只在主机或 ARM64 虚拟机使用。平板侧的 [#M29 和 #M30 诊断](../../diagnostic/shadow/)只产生数字报告，不加载 Android 系统。[验证记录](../../../docs/validation.md)和[验证记录](../../../docs/validation.md)分开记录。


[view.h](view.h) 用完整路径区分 hardware 与 hardware.sku，旧分类器会将它们算作重名。#M29 仍对额外的来源返回 08。#M30 的 [attribute.h](attribute.h) 单独记录受关注的字段和一小组预定义值，实测是 fstab_suffix=default。旧路径继续拒绝。第二个缓冲区内的两份解析结果为 19a11 和 19a09，代表 B 和 A。它们没有作为实际启动参数传给系统。虚拟机固定样本没有使用个人标识或真实的完整启动参数。

[compare30.py](compare30.py) 使用原厂 GKI 6.1.75、[第一阶段测试程序](../stage/)和 18 组合成记录。表文件在实验中是空文件。测试 PID 1 调用 Android 15 r1 的参考逻辑，不会启动厂商服务或挂载 Android 分区。两种后缀的结果见[验证记录](../../../docs/validation.md)。


[memory/check_trees.py](memory/check_trees.py) 只从四棵已知的本地参考树生成匿名的大小、对齐、允许范围及三项属性。没有导出树本身。12 个请求共 423,628,800 B。10 个位于 4 GiB 以下，1 个要求高地址，1 个给出覆盖整个地址空间的范围。四个测试窗口与 11 个允许范围相交。此处的相交只说明可能分配到该范围。

[memory/pressure.py](memory/pressure.py) 做 9 次无磁盘启动，检查 108 个实际分配决定。未保护的 B 窗口在施压时被占用。该组的内核和设备树不在目标物理地址，所以另设对照保留。之后的 [menu.py](memory/menu.py) 将原厂内核实际放进虚拟机的目标地址。它只接受两份写死的合成记录，不是设备上的通用转换工具。

| 模拟场景 | 已核实的边界 |
|---|---|
| 普通内存 #M23、普通和受压内存 #M30 | 原厂内核从树指向的副本读 A。实验 PID 1 前后核对 B，外部复位后默认进入 Linux 的 /init |
| [测试程序重启、早期中断](memory/restart_vm.py) | 一组由 PID 1 请求重新启动，另一组在内核读到配置后、第一进程运行前通过 QMP 复位。均回到 15 秒菜单，默认进入 #M30 |
| [7 个故障](memory/refuse.py) | 占用三个目标的首个页面、破坏内核或目标副本、改变旧指针界限、缩短内存表缓冲区。移除退出 EFI 启动服务的调用，原始 B 完好，三块可再申请并释放。返回暂停倒计时的菜单，保留两行错误，手动选 Linux 后进入 #M30 |

虚拟机使用 5 GiB 内存。返回路径同时调整外部设备树和 Linux 压缩包的内嵌虚拟机设备树。只调整前者时，内核位于 0x16bc00000，超过内嵌树声明的 0xffffffff，回程触发异常。调整内嵌树后同一地址能进入 /init。清零检查在 Linux 输出诊断报告时进行，保留前 192 B 并清零后 1,856 B。进入 /init 后内核已经释放 __initdata，不能再把同一物理地址当作那份报告。


使用 [内存来源实验](../memory/) 的无网络、无设备透传、无主机目录映射的 ARM64 构建环境。仓库不分发内核二进制、厂商归档、备份或测试日志。仅在 Mac 私有目录用下列命令生成 geometry.json。trees 指向先前验证的四份 merged0.dtb 至 merged3.dtb。

~~~bash
PYTHONPATH=dualboot/diagnostic/staging python3 -B dualboot/research/hierarchy/memory/check_trees.py "$trees" > geometry.json
shasum -a 256 geometry.json
~~~

应得到 51e94b8f36cd499a6e4956735e1d717c8ea78688ca4a2eba09b110c6717db12e。仅传入几何文件。在容器 /tmp 下新建 test30。将 [native-protect](../memory/native_ram.py) 生成的 dual 目录顶层输入文件复制到 menu-ref，不带结果目录。并列放置 dt-lib 及 [stage26](../stage/) 的 guest.cc、diskless.py、gki.raw。将 memory 里的脚本、geometry.json 和 [refuse_ram.py](../memory/refuse_ram.py) 放到 stage26。

从 #M23、#M30 各复制一份干净的 Linux 测试输入到 linux23、linux30。各需要 Image、muyu.dtb、inplace-el1.dtb、loader.c、pack.py、pack_m19.py 至 pack_m21.py，以及对应的 compress、wrap 脚本。每个目录各放一份 [linux_vm.py](memory/linux_vm.py)。这些脚本只重建带虚拟树的 Linux 加载器，不操作原构建目录。

~~~bash
set -euo pipefail
(cd linux23 && python3 -Bu linux_vm.py 23)
(cd linux30 && python3 -Bu linux_vm.py 30)
mkdir menu
cd stage26
python3 -Bu pressure.py
python3 -Bu restart_vm.py prepare
for spec in 'plain 23' 'plain 30' 'busy 30'; do
    read -r name version <<< "$spec"
    python3 -Bu menu.py "$name" "$version" | tee "../menu/$name$version.log"
done
for test in guest early; do
    python3 -Bu restart_vm.py "$test" | tee "../menu/busy30$test.log"
done
for test in bad-copy busy-image busy-rd busy-tree image-crc short-map bad-pair; do
    python3 -Bu refuse.py "$test" | tee "../menu/guard-$test.log"
done
python3 -IB verify.py ../menu
~~~

应在全新的工作目录运行。这里的完整菜单只在 QEMU 下运行，真实平板没有这些入口。截图和日志仅存于私有工作区。
