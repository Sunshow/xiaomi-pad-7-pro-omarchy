# ARM64 离线引导实验

[双系统现状与启动证据](../../docs/dualboot.md) · [诊断源码](../diagnostic/)

此目录记录从临时菜单到原厂 A 回程的研究过程。实机运行的常驻版本见 [MUYU / 48](../native/)。这些脚本属于独立的实验阶段，不能直接用于部署。

## 后续实验索引

| 问题 | 对照实验 |
| --- | --- |
| 哪些内存仍被使用 | [分层属性和内存压力](hierarchy/)、[保护区](reserved/)、[串口反馈](feedback/)、[显存](scanout/) |
| 怎样识别正确分区 | [线性映射](linear/)、[只读挂载](readonly/)、[根目录切换](transition/)、[时钟与驱动](mapping/early_modules.md)、[固件范围](mapping/firmware-bounds.md) |
| Android 的启动条件 | [第一阶段](firststage/)、[原厂校验](verified/)、[菜单虚拟机](menuvm/)、[重启消息](power/) |
| 当前槽与下次启动目标 | [启动服务](slotclient/)、[更新与回程](mapping/return-path.md)、[临时直启对照](hyperos/)、[原厂 A 对照](stockpath/) |

## 复现范围

[离线测试](../native/test.sh)使用合成数据。其他实验依赖各阶段已核对的输入、独立构建目录、ARM64 Linux 和特定 QEMU 版本。请在无网络、无设备透传的隔离环境运行。客户机的 PID 1 测试程序只能在对应虚拟机内执行。不要在宿主机运行厂商代码或把物理设备映射给实验。

公开版的输入目录为 `inputs/slot_a`、`inputs/slot_b` 和 `inputs/lab`。启动文件、系统卷样本、构建中间文件和原始记录均不提供。文件名中的槽名指实验时的内容，B 的早期原始备份不能替代同版输入。公开版保留样本的离线校验，移除了读取真实 super 分区的采集函数。

## 早期实验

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
