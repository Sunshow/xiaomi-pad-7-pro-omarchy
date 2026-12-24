# 原厂内核从哪里读取可用内存

**只在 QEMU virt 内测试。** 这组程序核对同一个原厂 Android 6.1.75 内核的两种启动入口。它们使用 Ubuntu EDK II、合成设备树、合成内存盘和测试 PID 1。没有运行 HyperOS 或挂载真实分区。不要把虚拟地址、固件或实验程序用于平板。

## 为什么需要比较两种入口

[板级集成](../../uefi/integrate.py)没有打包 RamManagerDxe。[#M21 之后的布局](../../diagnostic/inplace/)为 EFI 提供 80 MiB 和 256 MiB 两段常规内存，中间为 32 MiB 原始数据保留区。核对 [#M27](../../diagnostic/shadow/) 中的静态表，常规内存与启动服务数据合计约 416 MiB。这些数字描述编译时的分配范围。设备运行时的最终 EFI 内存表尚未完整测量。

在 3 GiB 虚拟机中，对同一段 1 GiB 内存分别更改设备树声明或 EFI 分配类型。内核和测试程序相同。以下容量来自内核早期日志，单位为 KiB。

| 用例 | 进入方式和输入 | 可用 | 总量 |
|---|---|---:|---:|
| dt-gap | EFI，设备树省去 1 GiB，EFI 将该段标为 LoaderData | 2,921,352 | 3,145,728 |
| dt-noefi | 同上，命令行另加 noefi | 2,921,352 | 3,145,728 |
| efi-reserve | EFI，设备树完整，EFI 将该段标为保留 | 1,874,824 | 3,145,728 |
| native-gap | ARM64 Image，使用与 dt-gap 相同的树和内存类型 | 1,938,560 | 2,097,152 |
| native-full | ARM64 Image，使用与 efi-reserve 相同的树和内存类型 | 2,961,536 | 3,145,728 |
| native-el1 | 同上，切换到 EL1，使用 HVC 调用 PSCI | 2,982,016 | 3,145,728 |
| native-protect | EL1，在树中另为原始数据保留 32 MiB，设置 no-map | 2,949,312 | 3,145,728 |

本组 EFI 启动沿用固件的内存描述。命令行加 noefi 后仍然如此。按 [ARM64 Linux 启动协议](https://docs.kernel.org/arch/arm64/booting.html)交接时，原厂内核打印 **UEFI not found**，总量随设备树变化。此时 EFI 保留属性本身无法保证原始数据所在的页继续保留。native-protect 的内核日志确认了 32 MiB 区间，可用容量比 native-el1 少 32,704 KiB。

## 交接与失败边界

- [EFI 对照](efi_ram.py)沿用[独立内存盘地址实验](../initrd/)的 audit8。交接前，QMP 读取并逐字节比较原树、更新两个地址的树副本、原始 B 与合成 A 内存盘。
- [原生入口](native_ram.py)用同一个解压程序，先申请原厂内核声明的完整空间，再准备内存盘及树副本。[交接代码](native.inc)核对头部、长度、内存范围、复制结果与 CRC。测试端还比对全部 35,817,984 B 的原厂 Image 和补零到 36,503,552 B 的尾部。按协议退出 EFI 并进入原生入口，未修改内核代码。
- 七组均得到 cfg=a、early=a、later=a、current=a、active=b。后两者来自模拟服务。由 QMP **外部复位**，默认菜单截图相同，15 秒后进入 #M23 的 /init。没有证明 Android 的实际重启行为。
- [六组反例](refuse_ram.py)依次占用内核、内存盘、设备树目标的第一页，或制造内核副本损坏、原指针边界不符、内存表缓冲区不足。测试版移除了退出启动服务的调用。六组都检查原始 B、重新申请并释放三个区间，返回暂停倒计时的菜单，手动选 Linux 成功。**退出启动服务后发生的故障无法据此保证恢复。**

## 隔离复建

沿用 [initrd](../initrd/) 的断网 ARM64 容器和 dual 目录，保留 vm-route/audit8/dual、dt-lib、qmp.py 及它的依赖。将本目录源码也放到 dual。另需 stage26/gki.raw 和与 [#M23](../../diagnostic/packed/) 匹配的同级目录 ../test23 中的 virt-el1.dtb、loader-el1.efi。固定输入不随仓库分发。各用例使用独立新目录，先运行 native-full 再运行六个失败用例。

~~~bash
set -euo pipefail
mkdir vm-memory
run_case() {
    local driver="$1"
    shift
    for name in "$@"; do
        python3 -Bu "$driver.py" "$name" | tee "vm-memory/$name.log"
    done
}
run_case efi_ram dt-gap dt-noefi efi-reserve
run_case native_ram native-full native-gap native-el1 native-protect
run_case refuse_ram busy-image busy-rd busy-tree image-crc bad-pair short-map
python3 -IB verify_ram.py vm-memory
~~~

[复核程序](verify_ram.py)只读取上述测试记录。真实设备还需核对引导程序补充后的内存段、动态保留区、设备树中的其他引用、驱动以及厂商服务是否改变下次启动目标。实机菜单仍锁定 HyperOS。
