# #M7 交接阶段诊断

RAM / 05 的菜单能出现在真机，#M6 实测后运行的内核却是 #11。为定位加载到用户态之前的中断，这个临时内核在 EFI stub 的五处显示数字。屏幕上的大号数字在倒计时消失后出现。左至右的短条与数字同步。只记录最后一个看到的数字。没有看清时保留为未知。按键和原来的两行错误显示都沿用 RAM / 05。

| 数字 | 代码已经执行到哪里 |
|---|---|
| 1 | 进入 Linux EFI stub，已有 Loaded Image 协议，准备处理命令行 |
| 2 | handle_kernel_image 返回成功，内核位置已经确定 |
| 3 | 平台特性检查通过，setup_primary_display 已返回。此处不保证主显示器设置成功 |
| 4 | 已准备新设备树，下一步进入 efi_exit_boot_services，包括获取最终内存图 |
| 5 | 固件启动服务已退出，准备调用 efi_enter_kernel。还没有证明到达 start_kernel |

数字只证明执行到该点。显示设备切换、看漏或未命中显示模式都可能造成缺号。最后一个可见数字不能直接等同于故障点。最终内核用[只读识别器](../identify.py)核对。没有看到数字时先核对是否出现原有报错、再次显示启动标志等现象。

## 边界

- 仅匹配本机的 GOP 模式，3200 × 2136、每行 3200 像素、BGR 32 位、帧缓冲起点 0xE3940000、长度 27,340,800 B。只画居中的 960 × 680 像素。数字 5 沿用 4 时核实的地址，退出启动服务后不再调用固件接口。板级实现见 [SimpleFb.c](https://github.com/UniXNU/uefi-sheng/blob/f8cd5789f33614fabee0901fbb512b050efbaa58/Silicon/Silicium/SiliciumPkg/Drivers/SimpleFbDxe/SimpleFb.c)。
- 每次显示用 ARM 计数器保留约 0.8 秒，有循环上限。诊断会改变时序，显示期间中断也会影响实际停留时间。本机显示模式不匹配时不画图、不等候。此代码只供临时测试，不应进入生产内核或系统更新。
- 未更换板级固件、菜单、DTB 或内嵌 initramfs。只调整隔离副本里的 Linux 构建标识和 EFI stub。编译后 Image 保持 63,443,456 B，内嵌 initramfs 的起点后移 32 B，内容未变。与[合成树搬移实验](../../research/preserve/)分开，未启用 Android。
- [overlay.py](overlay.py)只适用于原始生产构建树的隔离副本。Linux 侧新增代码按 GPL-2.0-only，相关内核源码保留原许可。其余原创测试脚本按文件头许可。

## 离线复现

只在断网、无设备映射的 ARM64 构建容器内操作。工作目录为生产 #11 构建树的临时副本。将原来 usr/initramfs_inc_data 的副本放到 /input/stock.cpio.xz，将本目录 overlay.py、display.h、checkpoint.inc 放入 /input。使用与 #11 相同的构建用户、主机名和 GCC 13.3.0。[覆盖脚本](overlay.py)逐项检查源码与内存盘摘要。保留原构建树的 KBUILD_BUILD_USER 和 KBUILD_BUILD_HOST。

```bash
set -eu
python3 -IB /input/overlay.py
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp /input/stock.cpio.xz usr/initramfs_inc_data
```

另在隔离测试目录准备 [marker.py](../marker.py)、pack_m7.py、screen.S、screen.py、原 RAM / 05 的 original.img、#11 的 production 和 #M7 的 Image。使用 Python 3、Pillow、Clang、LLVM、QEMU 8.2.2。

```bash
set -eu
python3 -B pack_m7.py
python3 -B screen.py
```

屏幕测试仅在 QEMU 的虚拟内存中模拟 GOP，以本版固定的函数和变量地址调用编译后的五个绘制点，核验五组像素和五种不匹配的配置。常规 QEMU 启动测试中显示模式不匹配，单独核对进入 start_kernel 后的版本信息。两者均不能替代平板实测。完整镜像文件 SHA-256 为 `4b63d154f40587daa69e45b9642d26f3c6cd990f2cc3045cfd88adfc04bebd26`，仅用于临时诊断。

## 在同一次虚拟机启动中核对数字和入口

[virtual_panel.c](virtual_panel.c)仅供无显卡的 QEMU virt 和 Ubuntu EDK II 使用。先向虚拟固件申请保留的客户机内存，再提供单个显示模式和菜单用到的填充、复制接口。在显示范围之外的另一页记录 ExitBootServices 事件通知。测试程序内嵌已核对过的 RAM / 05 UniXNU.efi，独立的只读数据盘取自 #M7 镜像。该程序和虚拟屏幕均不打入临时镜像。

准备固定版本的 [MdePkg 头文件](../../uefi/sources.lock)，将 MDE_INCLUDE 设为其 MdePkg/Include 目录。将打包结果 muyu-menu-ram.img 命名为 ram05-m7.img。工作目录另放 UniXNU.efi、[pack.py](../../uefi/pack.py)、[marker.py](../marker.py)、[verify_handoff.py](../verify_handoff.py)、pack_m7.py 和本目录两个虚拟屏幕测试源文件。在提供 QEMU、mtools 和 dosfstools 的 ARM64 隔离环境中运行。QEMU_EFI 指向 Ubuntu AArch64 的 QEMU_EFI.fd。

```bash
set -eu
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin -fshort-wchar -I"$MDE_INCLUDE" -I"$MDE_INCLUDE/AArch64" -c virtual_panel.c -o panel.obj
lld-link /machine:arm64 /subsystem:efi_application /entry:Panel /timestamp:0 /nodefaultlib /out:panel.efi panel.obj
python3 -Bu panel_boot.py
```

[panel_boot.py](panel_boot.py)记录了原版 15 秒菜单和 1 到 5 的完整画面区域。五个数字的像素摘要与单独测试相同。前四次采样没有退出通知，第五次已收到通知。随后跟踪到 start_kernel，虚拟内存中的版本、横幅与 build ID 均对应 #M7。测试在此停止。

实机最后看到的数字也是 5，用户没看到小米标志，随后进入 Omarchy。此时三处内核证据均为生产 #11。后续只可把 5 当作 EFI stub 的最后一个可见节点。详见[实测限制](../../../docs/dualboot.md)。
