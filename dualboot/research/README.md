# ARM64 离线引导实验

[双系统现状与启动证据](../../docs/dualboot.md) · [诊断源码](../diagnostic/)

这里的实验在主机或 QEMU 运行，未接入 [RAM / 04](../uefi/) 构建。实验不生成 Android boot 镜像，不需要接平板。

## 当前研究

实机可从临时菜单进入 Omarchy。以下 Android 测试程序只运行于隔离环境，模拟当前槽和活动槽。原厂内核、厂商文件、运行记录及临时构建产物请留在本机。下列目录是相互衔接的实验，脚本中的固定摘要用于核对同一批输入，单独克隆仓库无法复现依赖私有输入的测试。

- [memory/](memory/) 比较 EFI 及 ARM64 原生入口采用的内存范围。六个异常在交接前返回菜单。
- [initrd/](initrd/) 检查原厂 GKI 选用的内存盘。在[独立副本](copy/)准备完毕后才重定向树副本的两个地址。
- [stage/](stage/) 和 [mapping/](mapping/) 检查两阶段选槽、挂载规则与存储检查点。[format/](format/) 比对解析行为。
- [unwind/](unwind/) 检查 EFI 子程序返回时的资源释放和恢复。
- [gki/](gki/) 在通用虚拟机里使用原厂 GKI 和自建 PID 1，给出合成设备树与内存盘。
- [choice/](choice/) 用同一菜单验证两种选择、取消、故障和重启，检查模拟槽位与 19 条 fstab 规则。
- [args/](args/) 验证启动参数、充电与 Recovery 判断、用户程序运行前中断和异常返回。没有在平板上运行 Android。
- [paired/](paired/) 复用 #M21 和通用 EFI，核对压缩 Linux、原厂 GKI 共存时 Linux 能否进入 /init。没有从菜单启动 GKI。
- [check_slot_consumers.py](check_slot_consumers.py) 在临时目录构建只读参考程序。输入为高通 CAF `b79447ff6fe3fe27983b26b387215a80133da184` 对应的 `qti.cpp` 和 `gpt.h`、AOSP Android 15 的 [slotselect.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/fs_mgr/libfstab/slotselect.cpp) 和本机备份中的 `first-stage.fstab`。摘要由脚本固定。将四份文件放在无设备透传的临时目录，用 `python3 -IB /path/to/check_slot_consumers.py` 执行，需要 g++ 和 C++17。只模拟属性和 GPT。实际服务另见[实机分析](../../docs/dualboot.md)。

## 早期实验

- [preserve/](preserve/)只使用合成树和合成内存盘，在 QEMU 中检查 RAM / 05 首次搬移前暂存数据的效果。未集成进 [#M6 对照版](../diagnostic/README.md)。
- [slot_state.py](slot_state.py) 只模拟原厂在选好槽位后的重试判断。运行 `python3 -B -m unittest -v dualboot.research.test_slot_state` 可检查样本、边界、成功位和输入错误。模型没有设备接口，不输出分区表。见[研究与限制](../../docs/dualboot.md)。
- [lab.py](lab.py) 使用现有 pack.py 的 FAT16 打包、检查和逐文件回读方法。只接受本机 #11、匹配的 DTB、原厂内核、指定的压缩件、菜单和配置。
- [probe.c](probe.c) 在通用 UEFI 的串口报告结果。用 EFI 解压协议展开文件。Android 内核加载后立即卸载，只有 Omarchy 可以执行。这里依次测试两个文件，在产品菜单中应只读所选系统的文件。
- [handoff.py](handoff.py) 使用原临时镜像和合成的设备树、内存盘，在板级固件入口暂停。比对 x0 和内存内容。三项故意重叠的用例应观察到数据改变。原入口没有针对 Android 启动内存盘的保护，测试通过表示已复现此风险。

## 本地单元测试

使用 Python 3.9 或更高版本，在仓库根目录运行，无需镜像、工具链或设备。下方虚拟机实验另需持有固定版本的本地构建文件。

```bash
python3 -B -m unittest -v dualboot.research.test_slot_state dualboot.diagnostic.test_identify
python3 -B -m unittest discover -v -s dualboot/diagnostic/native -p test_read_m15.py
```

## 手工复建早期双内核加载测试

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
