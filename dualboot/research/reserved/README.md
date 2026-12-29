# 只在交给原厂内核的设备树副本里保护原始数据

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

平板上的 [#M31](../../diagnostic/placement/) 已经验证三块指定内存能够同时申请、清零和释放。以下实验仅在断网的 ARM64 容器中运行，使用两块只读虚拟 FAT 和 5 GiB 的 QEMU virt。未透传平板设备。内核为备份的原厂 6.1.75 GKI。内存盘、配置、外设、启动状态和 PID 1 都是测试输入。Linux 返回项固定为 #M30。没有运行完整 HyperOS。


把原始设备树放在 0xb68b0000，把原始内存盘放在 0xb6ab1000。二者都在 0xb6000000 起的 32 MiB 中。原始树不带此范围的保留节点。EFI 在进入内核前保留这块区域。使用原生 arm64 入口时，原厂内核根据收到的设备树分配内存。

| 同一份受压虚拟内存布局 | 原始 32 MiB 内的分配 | 其他观测 |
|---|---|---|
| [只修改两个指针的对照](control.py) | test05 使用前 16 MiB，test10 使用后 16 MiB | 到实验 PID 1 仍能读回原字节，不能用一次读回代替所有权检查 |
| [运行时加入 no-map 的副本](virtual.py) | 12 项分配均未进入原区 | 内核日志确认 32 MiB nomap non-reusable。外部复位组在实验 PID 1 再次逐字节核对整个原区 |

三次返回测试分别使用外部复位、实验 PID 1 主动重启、加载 bootconfig 后在 /init 前中断。均重现菜单并默认到达 Linux #M30 的 /init。地址冲突、空间不足、原内存盘地址错误和新树副本损坏四组均在退出 EFI 启动服务前返回菜单，暂停倒计时，手动选择 Linux 有效。异常版本移除了 ExitBootServices 调用，验证清零、释放、原始输入复读和三块空间的重新申请。不推断退出 EFI 启动服务后也能按同样方法恢复。


1. [protect.c](protect.c) 委托 [retarget_pair](../initrd/retarget.c) 核对输入和原来的两处指针，仅改独立副本。检查源和目标的完整缓冲区边界、2+2 单元、空 ranges、空保留表、12 个动态条目及固定范围。静态参考树中两个 demura 项的 reg 是全零占位。输入必须是本次固定的原始内存盘位置、长度和目标位置。
2. 在副本的 /reserved-memory 下新建 original@b6000000，包含 reg 和空 no-map。重新打包并定位，检查地址、大小和两个新指针。失败后整块作废。临时菜单中复核完整目标树的 CRC，交接前清理整个 2 MiB 设备树目标区的缓存。
3. [fixtures.py](fixtures.py) 和 [check.c](check.c) 使用系统 libfdt、地址及未定义行为检测器，在四棵静态小米树和一棵虚拟树的副本中加入 4 或 8 字节的合成地址。逐项对照节点顺序、全部属性、原始版本和保留表。10 组通过，23 组错误均拒绝。QMP 独立读取两个内存盘、设备树、原厂内核和整个原始区。
4. 这项保护只约束接受上述设备树的内核。不能约束 DMA、固件写入、厂商服务、GPT 更新、下次开机选槽或普通启动模式。不能将虚拟机程序安装到平板。


在私有工作区用已保存的记录核对。详见[验证记录](../../../docs/validation.md)。

完整复建仅适用于本机已有的隔离容器。新建 /tmp 下名为 guard31 的独立目录。在其中准备以下副本。不要复用上一轮的输出目录。

- 从 [#M30](../hierarchy/) 的 test30 复制 dt-lib、stage26 和 menu/busy30/dual。最后一个目录命名为 source。另取 menu/busy30guest/dual 下的 synthetic.c 和 initrd 放入 guest。保留 stage26 的 geometry.json、gki.raw、refuse_ram.py。建立空目录 menu。
- 将四份固定参考树 merged0.dtb 至 merged3.dtb 放入 host。将 [references.py](../../diagnostic/staging/references.py) 和本目录的源码放在 guard31 顶层。原输入散列见私有 guard/inputs.txt。以下命令在此隔离目录执行。

~~~bash
set -eo pipefail
cp source/virt.dtb host/virt-base.dtb
fdtput -r host/virt-base.dtb /reserved-memory/original@b6000000
bash build.sh
for mode in reset guest early collision capacity wrong-pair post-copy; do
    python3 -Bu virtual.py "$mode" 2>&1 | tee "$mode.log"
done
python3 -Bu control.py 2>&1 | tee control.log
~~~

[verify.py](verify.py) 还核对一组独立的[错误显示补丁](../../uefi/fit-errors.patch)回放。其记录保存于 display/fitted，与主实验分开。复建该组还要重编 UniXNU 和嵌入它的虚拟面板。主实验保留原来的菜单版本。[菜单显示测试](../../uefi/tests/)包含报错排版检查。
