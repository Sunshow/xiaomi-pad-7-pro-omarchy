# 虚拟机从菜单启动原厂 GKI

实验仅针对通用 QEMU virt 和 Ubuntu EDK II。菜单的默认项在**虚拟机副本**中放入专用测试程序。它把虚拟设备树交给 EFI，使用 LoadFile2 提供两个自制 LZ4 归档和合成 bootconfig。运行本机已有的原厂 GKI，PID 1 只挂载 proc，检查槽后缀和两个归档是否都有效。没有运行 HyperOS 用户空间或挂载真实系统分区。

使用无网络、无主机目录映射、无设备透传的 ARM64 容器。需要 QEMU 8.2.2、Ubuntu QEMU_EFI.fd、GCC 静态运行库、Clang、LLD、Mu_Basecore 头文件、lz4、mtools 与 dosfstools。使用空测试目录，放入本目录四份源文件、[probe.c](../probe.c)、[pack.py](../../uefi/pack.py)、[菜单配置](../../uefi/unixnu.toml)、前述诊断构建中的 panel.efi、virt-el1.dtb、virt-el2.dtb。gki.raw 和 GKI.z 仅取自[双压缩实验](../paired/)的私有目录。输入摘要见 diskless.py 与 menu.py。

~~~bash
gcc -std=gnu11 -Wall -Wextra -Werror -Os -static -s init.c -o lab-init
python3 -IBu diskless.py controls
for mode in a b a710 bad; do
    python3 -Bu menu.py "$mode"
done
~~~

8 组直启验证 A、B、缺失和冲突等不同输入。菜单实验 3 组启动到测试 /init，1 组数据损坏在启动前被拒绝。详见[验证记录](../../../docs/validation.md)。测试程序只接受通用固件，临时 FAT 以只读方式连接。不要把程序或虚拟设备树放进平板镜像。
