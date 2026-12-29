# RAM / 05 至 RAM / 44 启动诊断

> 以下是分阶段的实验源码。日常使用见[常驻菜单](../native/)和[开机与回程](../../docs/dualboot.md)。请勿将这些实验镜像刷入启动分区。

#M18-C 至 #M36 和 #M40 默认项共 21 次实测直接启动 Omarchy。早期版本锁定 HyperOS。RAM / 37 起用第二项手选原厂内核测试，执行受限的检查程序。RAM / 45 的 Android 用户空间对照见[实机研究](../research/hyperos/)。

## 按问题选择代码

| 范围 | 检查内容 |
|---|---|
| [原生入口与复制](native/) | #M8 至 #M19 的早期控制台、代码差异定位、复制前缓存处理和离线测试 |
| [测量](staging/)与[原址保护](inplace/) | #M20、#M21 检查原厂树与内存盘能否在菜单加载前后保持完整 |
| [归档](ramdisk/)、[压缩加载](packed/)与[试分配](preload/) | #M22 至 #M24 检查边界、解压 Linux 和加载后卸载原厂内核。平板没有从菜单执行 Android |
| [模式字段](modes/)、[XBC 解析](xbc/)和[独立副本](shadow/) | #M25 至 #M27 区分槽位来源、启动模式及候选配置。副本不会用于启动 |
| [虚拟机实验](../research/) | 仅在 QEMU 比较原厂内核的 EFI 和 ARM64 入口、两阶段读数与失败路径 |

## 后续阶段

- [#M28–30](shadow/) 解释同名父键、分层属性和保留内存。随后依次核对[放置位置](placement/)、[设备树](rehearsal/)和[组合输入](combined/)。
- [显示](display/)、[有效区域](viewport/)与[机型](board/)对应 #M34–36。原厂内核手选先做[无盘测试](diskless/)，随后测试[只读存储](storage/)和[时钟依赖](clocks/)。
- RAM / 40–44 依次检查[系统卷](volumes/)、[返回条件](returncheck/)、[固件与挂载](selection/)、[启动校验](origin/)和[签名参数](measurement/)。

## 选择测试

- 只有仓库源码时，从根目录运行以下离线单元测试，覆盖构建号、启动日志、内核 notes 与重试计数。无第三方依赖。
- 已有匹配的 #11 构建产物时，可以在隔离副本复建原 RAM / 05，再分别检查 [#M7 的 EFI 阶段](phases/) 和 [#M8 至 #M19 的内核诊断](native/)。
- 入口和虚拟屏幕测试依赖具体内存布局、工具链和输入摘要。仓库没有附带这些二进制文件。不要放宽校验来适配其他构建。

```bash
python3 -B -m unittest -v dualboot.diagnostic.test_identify dualboot.research.test_slot_state
python3 -B -m unittest discover -v -s dualboot/diagnostic/native -p test_read_m15.py
```

## 原 RAM / 05 的现场读数

在“选择启动系统”右边拍下橙色的两行。15 秒内不按键会自动选择 Omarchy。若时间不够，短按任一音量键停住倒计时，记好后用音量键回到 Omarchy，短按电源继续。遇到异常不要选择清除数据。这些读数来自原厂 Fastboot 临时启动。

| 读数 | 含义 |
|---|---|
| FDT | Y 表示 x0 所指的扁平设备树在允许的 RAM 范围内，libfdt 检查通过且有 /chosen。短横线表示 x0 为空，R 表示对齐或区域不合，H 表示头部、长度或源镜像重叠检查未通过，F 表示树校验失败，C 表示无 /chosen |
| RD | Y 表示找到有效的启动内存盘地址范围，后面是向下取整的 MiB。短横线表示未取得起止地址，R 表示地址异常或重叠，不读取尾部。此项不校验 ramdisk 的实际内容 |
| MAP | 两位十六进制标志之和。01 表示树与菜单目标区相交，02 表示内存盘与目标区相交，04 表示与原始入口镜像相交，08 表示树和内存盘互相重叠，10 表示固定保留区与目标区有交集，20 表示固定保留区信息不完整 |
| DT、CMD、CFG | 依次取自默认 /firmware/android 节点、/chosen/bootargs、内存盘尾部有效 bootconfig 的槽后缀。A 或 B 表示明确读到，短横线表示没有读到，CFG 为 0 表示尾部校验通过但没有读到相应键，叹号表示格式、校验或来源冲突 |
| ALL | 合并各来源明确读到的后缀。叹号表示有异常或不同来源互相矛盾。问号界面表示菜单没有读到报告 |

诊断只检查本机已知 RAM 区域、v17 FDT、最多 128 MiB 的内存盘范围和最长 32,767 B 的 bootconfig。槽位解析只支持上述默认节点和常用的扁平参数写法，不能覆盖 Android 的属性服务或厂商自定义解析。MAP 的目标区保守取 0xB0000000 至 0xCC000000，右端不含。固定保留区检查针对头部保留表及 /reserved-memory 下有 reg 的直接子节点，未模拟动态内存分配。**MAP 00 只表示在已完成的检查里没有发现重叠**。只保留了数值结果，没有记录完整设备树、命令行、bootconfig 或设备标识。

入口先使用内嵌的 16 KiB 栈进行检查，再把 8 B 结果写入自身 RAM 中预留的 diag.bin 数据区。随后按原路径搬移。即使诊断发现冲突，仍按原来的 Omarchy 路径执行，**不会为 Android 保存原始数据，也不会跳转 Android**。Fastboot 临时启动时的参数可能与正常分区启动不同，不能单凭这些读数推断 Boot Control 的行为。见[离线测试](../research/)。

## 离线复建

沿用 [RAM / 04 的工具链和固定源码包](../uefi/README.md)。请把原版目录的内容和本目录的 .c、.ld、.py、.sh 文件复制到隔离容器内全新的 /test。按原指南准备 /dl、/test/Image 和 /test/muyu.dtb。转换脚本只在一次性副本中执行。使用 [sources.lock](../uefi/sources.lock) 固定的 libfdt 只读实现，按其 [BSD-2-Clause 许可](NOTICE.libfdt)保留上游版权及许可。原创代码为 MIT。无须连接任何设备。

```bash
set -e
cd /test
bash prepare.sh
cd /test
python3 overlay.py
source /test/env.sh
cd /test
bash build.sh
python3 pack.py
gcc -O2 -Wall -Werror -I/project/Platforms/Xiaomi/shengPkg/Drivers/ShengKeyInputDxe tests/keys.c -o keys
./keys
python3 -Bu test_entry.py
python3 -Bu test_ui.py
sha256sum muyu-menu-ram.img
```

test_entry.py 对实际入口做 14 项 QEMU 测试，只在虚拟机中将固件第一条指令改成原地等待。若另行放入本机 B 备份提取的第一棵静态树 base0.dtb，还会执行第 15 项。test_ui.py 在单独的 QEMU 通用固件下向测试盘提供合成报告，以验证排版、按键、错误和 #11 的 start_kernel。这些读数仅代表合成输入。

本次从空目录复建的文件为 67,010,560 B，SHA-256 为 `a95bf2dcd01ec0462ea6a797147b226b3ee16cb54ecae59c60594f286d05de00`。原 RAM / 04 镜像和源文件保留。其他版本见[验证记录](../../docs/validation.md)。

## 用 #M6 区分运行中的内核

原件与对照版均为 67,010,560 B，**画面都写 RAM / 05**。对照版 SHA-256 为 `df0381a5a2f9ed0dae3331468543d72f76f47e2f705a14473f9dca2caa1f99cf`。内核 Image 均为 63,443,456 B。

| 对照项 | 原版 #11 | 标识版 #M6 |
|---|---|---|
| Image SHA-256 | `6dfe762033e2ccacd2885ceb7b2604d420bf991814d63a0d829826e58cc26935` | `452eeff721848f9e0031b9e9c78bd04ee0aa48bd7535b9e42ceb17f826e48cce` |
| GNU build ID | `21f38029f58b2a73336a8e123a699b5d96dab815` | `597aed67ed1f211c88fd7df011e9fcacc7a20251` |

使用生产构建树的隔离副本、原时间戳和原始压缩 initramfs。只在最终生成 include/generated/utsversion.h 的目标设置 KBUILD_BUILD_VERSION=M6。全局设置会连带改动临时弱符号，导致布局改变，已弃用。保留原始模块发行号和 System.map。两处版本各变动 2 B，加上 20 B build ID 正好 24 B。生成对照版需要原 #11 构建树的独立副本，保留原构建身份、工具链和时间戳。

[marker.py](marker.py)只接受固定摘要、等长的普通文件，以独占新建方式输出。从仓库根目录运行，将原 RAM / 05、生产 #11 的 Image 和 #M6 的 Image 分别放在 inputs 目录。只在电脑上操作，保留原件。

```bash
set -eu
tempdir=$(mktemp -d)
python3 -IB dualboot/diagnostic/marker.py inputs/ram05.img inputs/Image inputs/Image-m6 "$tempdir/check.img"
shasum -a 256 "$tempdir/check.img"
```

[verify_handoff.py](verify_handoff.py)在 ARM64 Linux 隔离环境中使用 QEMU 8.2.2、通用 QEMU_EFI.fd 和两个只读虚拟盘。另建一个仅有 UniXNU.efi 的 EFI 盘，数据盘直接截取输入镜像的 FAT。准备上文所用的 pack.py、UniXNU.efi、marker.py、verify_handoff.py，原 RAM / 05 复制为 reference.img，含 #M6 的副本复制为 muyu-menu-ram.img。在该目录执行 `python3 -Bu verify_handoff.py`。程序比对 start_kernel 的连续 4 条机器指令，以及虚拟内存中的三处标识。没有经过板级入口，诊断区保留 PENDING，串口报告问号属预期。

[identify.py](identify.py)用于只读识别内核。它接收前一次 /proc/sys/kernel/random/boot_id 文件的 SHA-256，包含该文件末尾换行。仅在新会话、相同发行号、uname -v、同次启动唯一的 Linux version 日志及 /sys/kernel/notes 都匹配时返回 表中 #11、#M6 至 #M36 的已知版本或 #M48 对应标识。缺证据或未换会话时拒绝判断。在 #M6 和 [#M7](phases/) 测试返回后均通过标准输入只读运行，识别为 #11。#M7 已在平板显示数字 5。未安装到平板。此实验不包含[内存保护原型](../research/preserve/)，仍禁止由菜单进入 Android。

## 原生入口与早期控制台

[#M8](native/)把数字延伸到 Linux 原生入口。平板最后显示 9，随后出现小米标志，最终核对为生产 #11。#M9 从原始 #11 副本启用 efifb 早期控制台，不再显示数字。两组虚拟机测试均能在屏幕上读到预期报错。随后实测 #M9、#M11 和 #M13，最后一次拍到 A7 和内核 panic。当时尚不能常驻。见[后续读数](native/)与[实机记录](../../docs/validation.md)。
