# ARM64 离线引导实验

[双系统现状与启动证据](../../docs/dualboot.md) · [诊断源码](../diagnostic/)

这里的实验在主机或 QEMU 运行，未接入 [RAM / 04](../uefi/) 构建。实验不生成 Android boot 镜像，不需要接平板。

- [preserve/](preserve/)只使用合成树和合成内存盘，在 QEMU 中检查 RAM / 05 首次搬移前暂存数据的效果。未集成进 [#M6 对照版](../diagnostic/README.md)。
- [slot_state.py](slot_state.py) 只模拟原厂在选好槽位后的重试判断。运行 `python3 -B -m unittest -v dualboot.research.test_slot_state` 可检查样本、边界、成功位和输入错误。模型没有设备接口，不输出分区表。见[研究与限制](../../docs/dualboot.md)。
- [lab.py](lab.py) 使用现有 pack.py 的 FAT16 打包、检查和逐文件回读方法。只接受本机 #11、匹配的 DTB、原厂内核、指定的压缩件、菜单和配置。
- [probe.c](probe.c) 在通用 UEFI 的串口报告结果。用 EFI 解压协议展开文件。Android 内核加载后立即卸载，只有 Omarchy 可以执行。这里依次测试两个文件，在产品菜单中应只读所选系统的文件。
- [handoff.py](handoff.py) 使用原临时镜像和合成的设备树、内存盘，在板级固件入口暂停。比对 x0 和内存内容。三项故意重叠的用例应观察到数据改变。原入口没有针对 Android 启动内存盘的保护，测试通过表示已复现此风险。

## 本地单元测试

使用 Python 3.9 或更高版本，在仓库根目录运行，无需镜像、工具链或设备。下方虚拟机实验另需持有固定版本的本地构建文件。

```bash
python3 -B -m unittest -v dualboot.research.test_slot_state dualboot.diagnostic.test_identify
```

## 手工复建虚拟机测试

在隔离的 ARM64 Linux 临时目录准备 Python 3.12、Clang、lld-link、dtc、mtools、dosfstools、QEMU 8.2.2、QEMU_EFI.fd 和 [Mu Basecore](https://github.com/microsoft/mu_basecore/tree/cfb93724a06ff86ff5ba971413368a7809ee42a5) 的 TianoCompress 与 MdePkg 头文件。将本目录源码和 [pack.py](../uefi/pack.py)、[unixnu.toml](../uefi/unixnu.toml) 放在一起。另需本机同版的 UniXNU.efi、Image、muyu.dtb、muyu-menu-ram.img 和从已核验的 boot_a v4 备份单独提取的内核 gki.raw。设置 MU_INCLUDE 指向 MdePkg/Include，QEMU_EFI 指向通用虚拟机固件。请勿传入物理分区或使用设备透传。

```bash
set -e
export QEMU_EFI
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin -fshort-wchar \
  -I"$MU_INCLUDE" -I"$MU_INCLUDE/AArch64" -c probe.c -o probe.obj
lld-link /machine:arm64 /subsystem:efi_application /entry:Probe /timestamp:0 /nodefaultlib /out:probe.efi probe.obj
TianoCompress -e --uefi -o GKI.efi.z gki.raw
TianoCompress -e --uefi -o Image.efi.z Image
python3 -B lab.py ok
python3 -B lab.py bad-gki
python3 -B lab.py bad-linux
python3 -B handoff.py muyu-menu-ram.img
```

实测使用 Apple Clang 21 生成 ARM64 COFF 对象，其余工具运行于 ARM64 Linux。跟踪断言依赖 #11 的 System.map、内核入口的四条指令以及这版 QEMU 的输出格式。程序不会检查 Android 是否能进桌面。
