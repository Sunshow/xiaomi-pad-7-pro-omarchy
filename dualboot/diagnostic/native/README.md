# RAM / 05 从 EFI 进入 Linux 的诊断

**早期实验**　#M18-C 在平板上两次经菜单进入 Omarchy，#M19 保留缓存处理并移除早期诊断后仍能进入桌面。后续 [#M20 至 #M27](../../../docs/dualboot.md) 分别研究内存、内核加载和启动参数。当时的生产镜像为 #11。当前测试机已使用 [MUYU / 48 常驻菜单](../../native/)。

**早期实机结论**　#M8 最后显示 9，随后出现小米标志，进入生产 #11。菜单已把控制权交给 Linux，当时还不能用菜单替换 boot_b。#M9 和 #M11 实测均回到原系统。#M13 的录像证实了内核 panic，最后黄色标记 A7。详见[实机记录](../../../docs/dualboot.md)。后续 #M15 至 #M18 也未能直接进入桌面。

#M8 和 #M9 各自从 #11 的独立构建副本生成，保留 RAM / 05 的 15 秒倒计时、两行橙色错误提示、按键返回 Fastboot 和锁定的 HyperOS。两版均未启用 Android，也未合入[内存保护实验](../../research/preserve/)。原菜单、DTB 和压缩 initramfs 未改。不要按画面上的 RAM / 05 或内核发行号区分内核。返回桌面后以[当前会话的三项证据](../identify.py)为准。

## #M8 的数字

| 屏幕 | 对应代码已执行到的位置 |
|---|---|
| 5 | Linux EFI stub 已退出启动服务，尚未调用 efi_enter_kernel |
| 6 | 原生 primary_entry 已保存参数，进入时 MMU 开启 |
| 7 | 初始恒等映射已建立，处理器仍在切换前的映射下 |
| 8 | 已进入 start_kernel 和 setup_arch，early_ioremap_init 已返回 |
| 9 | setup_arch 中的 paging_init 已返回。之后才展开设备树、初始化启动内存和 PSCI 等 |

[overlay.py](overlay.py)锁定生产源文件摘要。[efi.inc](efi.inc)只接受本机 3200 × 2136、行宽 3200 像素、32 位 BGR、起点 0xE3940000、长度 27,340,800 B 的 GOP。退出启动服务后，检查目标 Image 初始化数据中的标记及其范围再启用后续数字。阶段 6、7 只在对应的 MMU 路径运行。阶段 8、9 使用 [early_ioremap](mapped.inc) 每次映射最多 16 行，写完即解除。每幅图保留约 0.8 秒，诊断会改变时序。数字 9 是最后设置的观察点，不能用它确定下一条故障指令。

## #M9 的早期控制台

#M9 没有数字。沿用 Linux 自带的 CONFIG_EFI_EARLYCON 与 SYSFB，通过强制命令行配置 earlycon=efifb 和 loglevel=5，启用 TER16x32 字体。保留 panic=20。可在普通控制台接管前显示警告和异常。显示依赖固件提供合适的帧缓冲，后续驱动可能清屏。记录屏幕时，建议从倒计时结束前开始录像，保留首次异常、pc、lr、Call trace 和重启提示。发生异常时可能需要手动重启。没有报错画面也不能排除内核异常。

| 文件 | #M8 | #M9 |
|---|---|---|
| Image，63,443,456 B，SHA-256 | `e3008cf1076ec01bf45eaab8bc0e45382b7538f58b3579f8008c3da69dd69451` | `f91ea16dfd31cf40c15ce07a92f51927b91cbf6d5a56f72487c1817e06a4201b` |
| GNU build ID | `96efa65153d30eab8e4058c9e4d8eb4c6ad95784` | `5c44f89660de266e4e0434f2950265a1de750645` |
| 临时镜像，67,010,560 B，SHA-256 | `bc3de67be608e88b6e2a1403307ed7fd8db458fe59a97181824297d6164e876e` | `d944fab9b9d5e6b2ed7683d3b16bc81650e58231052223fef157c3b069273c1d` |

## 在隔离副本复建

每个版本分别从已编译的 ARM64 #11 树开始，使用无网络、无设备映射、无主机挂载的临时容器，GCC 13.3.0。保留 #11 构建用户和主机名。以下命令从原始构建树的 include/generated/compile.h 读取这两个值。请先检查该文件。仓库不提供原始树、厂商固件或已编译的内核。将原 usr/initramfs_inc_data、原 DTB 分别复制成 /input/stock.cpio.xz、/input/sm8635-xiaomi-muyu.dtb。#M8 另将本目录的 overlay.py、digits.h、efi.inc 和 mapped.inc 放入 /input。以下命令只在临时源树根目录运行。Linux 侧新增代码采用 GPL-2.0-only，测试工具按各自文件头许可。

#M8 在副本中应用一次覆盖。

```bash
set -eu
python3 -IB /input/overlay.py
```

#M9 从原 #11 副本直接配置，不叠加 #M8。保留一份原始 .config 用于比较。

```bash
set -eu
test -e /.dockerenv
test ! -e arch/arm64/kernel/muyu-digits.h
echo '720e55ec23bd89d3597fb6a3927bbb5894f6853b2b5c448f2930b4771ffc41c4  .config' | sha256sum -c -
python3 -IB - <<'PY'
from pathlib import Path
t = Path(".config")
cfg = t.read_text()
assert cfg.count(" loglevel=7 ignore_loglevel ") == 1
assert cfg.count("# CONFIG_FONTS is not set") == 1
t.write_text(cfg.replace(" loglevel=7 ignore_loglevel ", " earlycon=efifb loglevel=5 ")
                .replace("# CONFIG_FONTS is not set", "CONFIG_FONTS=y\nCONFIG_FONT_TER16x32=y"))
with Path("init/Makefile").open("a") as out:
    out.write("\ninclude/generated/utsversion.h: KBUILD_BUILD_VERSION := M9\n"
              "include/generated/utsversion.h: KBUILD_BUILD_TIMESTAMP := Tue Dec 22 06:52:38 UTC 2026\n")
PY
make olddefconfig
```

两者各自构建。只有上表摘要和标识均匹配时再使用相应的固定偏移测试。

```bash
set -eu
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp /input/stock.cpio.xz usr/initramfs_inc_data
cmp /input/sm8635-xiaomi-muyu.dtb arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dtb
sha256sum arch/arm64/boot/Image System.map .config
readelf -n vmlinux | grep 'Build ID'
```

## 离线打包与虚拟屏幕

准备两个空测试目录。各自放入原 RAM / 05 的 original.img、原 #11 Image 命名为 production、新版 Image、[marker.py](../marker.py) 和本目录对应的打包、测试脚本。打包只接受固定摘要，结果反向替换后必须逐字节还原。两者各需 [pack.py](../../uefi/pack.py)、[verify_handoff.py](../verify_handoff.py)、原 UniXNU.efi 和[上一版](../phases/)的 panel_boot.py、pack_m7.py、panel.efi。后者由 [virtual_panel.c](../phases/virtual_panel.c) 按该版说明编译，SHA-256 为 `5935d747a04435332d02d93afb8627c97ec260be94eae62a86b545621af92502`。环境需 Python 3、Pillow、QEMU 8.2.2、mtools、dosfstools 和 Ubuntu EDK II。

在 #M8 测试目录运行以下命令。

```bash
set -eu
export QEMU_EFI=/usr/share/qemu-efi-aarch64/QEMU_EFI.fd
python3 -B pack_m8.py
mv muyu-menu-ram.img ram05-m8.img
python3 -Bu panel_native.py
```

在 #M9 测试目录运行以下命令。

```bash
set -eu
export QEMU_EFI=/usr/share/qemu-efi-aarch64/QEMU_EFI.fd
python3 -B pack_m9.py
mv muyu-menu-ram.img ram05-m9.img
python3 -Bu panel_console.py
```

[panel_native.py](panel_native.py)比对 5 至 9 的完整像素、固件退出通知、原菜单和内核标识。虚拟机只有低地址 3 GiB 时，内嵌的平板设备树让内核到 0x9FFFFF000 分配页表，访问失败。补充 0x9F0000000 至 0x9FFFFFFFF 的 256 MiB 虚拟内存后可看到 9。

[panel_console.py](panel_console.py)使用相同的 #M9 做两次独立启动。首次保留高地址空洞，在 paging_init 期间产生异常。第二次补充高地址内存，跟踪到 paging_init 返回，在 psci_dt_init 期间遇到虚拟机的 HVC 与内置树 SMC 不一致。两次都比对 printk、屏幕字体像素与调用栈，保存 during-paging 和 after-paging 下的截图与文字。虚拟机打印重启失败后，早期映射的告警可冲掉原日志。测试分阶段采样，并单独核对 machine_restart 路径、系统状态和屏幕提示。没有验证虚拟机最终停机。**两种错误均来自虚拟环境。实机 #M9 的观察结果另见下文。**

## #M9 至 #M15 的证据

| 版本 | 变化 | 验证范围 |
|---|---|---|
| #M9 | efifb 早期输出 | 平板报 ITS 表过大。健康 #11 也会缩表。未取得这版的致命异常 |
| [#M10](overlay_m10.py) | 保留早期控制台至设备初始化前，加阶段提示 | 仅虚拟机。内置树不提供 EFI 启动信息，MMU 开启时触发内核的非 EFI 引导检查 |
| [#M11](overlay_m11.py) | 退出 EFI 服务后清理缓存，按 ARM64 原生协议关闭 MMU 和数据缓存，再进入 primary_entry。要求 Image 以 2 MiB 对齐 | 两种虚拟环境都到 /init。平板出现英文后小米标志重现，最终为 #11 |
| [#M12](overlay_m12.py) | 从 #M11 单独分支，替换根切换辅助程序 | 仅在虚拟机测试，未带入后续版本 |
| [#M13](overlay_m13.py) | 从 #M11 增加 ITS、SMP 标记和左上角大字，恢复生产内存盘 | 平板最后显示 A7，随后出现 CPU0 的 SVE 同步异常及 panic |
| [#M14](overlay_m14.py) | 在四个时间点读取 kernfs_next_descendant_post 开头 16 字节并比较 | 仅虚拟机。正常样本通过，有意改变首条指令的虚拟样本检测到差异 |
| [#M15](overlay_m15.py) | 增加物理起点、四条读数与 arm64 异常指令回读。若采样不匹配就停止诊断启动 | 正常、采样差异和异常三种虚拟机情形都已验证。实机最后显示 T0，随后在 `__register_sysctl_table` 发生未定义指令异常 |

### 如何读屏

- A7 表示 arch_cpu_finalize_init 已返回。其后还有 vfs_caches_init、mnt_init、sysfs_init 等步骤。字母代表已通过的观察点。
- T0 在 setup_arch 之后，T1 在 A7 之后，T2、T3 分别在 vfs_caches_init 前后。X 后的数字表示同一采样阶段有差异。mismatch 自最低位起，每位表示一个 32 位字。预期值依次为 `d503233f a9be7bfd 910003fd a90153f3`。
- 若显示 X，保留 `base=` 和 `words=`。若显示异常，保留 ESR、Code、pc、lr 和调用栈。Code 行括号内是 arm64 用安全读取接口从异常 PC 位置取到的字。只能证明从数据侧读到了什么。若采样一致仍发生异常，还需核查采样与取指的时间差、指令缓存及实际映射。
- 只有早期内核态未处理异常且 PC 落在内核正文范围内才增加 Code 行。原来的异常处理和 panic 仍然有效。引导显示只用于本地诊断，未改变生产设备的调试设置。

### 离线核对 #M15 屏幕读数

[read_m15.py](read_m15.py) 只读取本地文件。用 Python 3.9 以上版本和固定的 #M15 原始 Image。将同一次启动中能看清的完整采样行、ESR、Code、pc 和 lr 按时间顺序转录到 UTF-8 文件。可保留时间戳。若没有采样行，保留屏幕中的构建号。它不能读取录像，也不能验证文字的来源。不要补全看不清的数字。先从原帧复核报错行。

```bash
python3 -IB read_m15.py Image capture.txt
python3 -IB read_m15.py Image result-trap/qemu-earlycon.txt --qemu
python3 -IB -m unittest discover -s . -p 'test_read_m15.py'
```

- 默认按本次 muyu 的静态 DXE 堆核对采样里给出的 Image 起点。虚拟机记录显式使用 `--qemu`，沿用下文 3 GiB virt 的地址范围。区间和对齐检查只能筛查异常读数。输出的物理地址由 `base + Image 偏移` 推算，未直接读取物理内存。
- `words` 从函数第一条指令开始。Linux arm64 的 `Code` 列出异常位置**之前**的四条指令和括号中的当前指令。当 pc 为 `+0x0` 时，只有括号内的字与采样首字对应。pc 为 `+0x10` 时，括号外的四个字才正好对应采样区。问号代表无法读取，不纳入比较。
- 比较仅针对 `kernfs_next_descendant_post`。若 Code 前四个字完整匹配函数中另一个偏移，程序提示复核，保留原始 pc。不要把错行、模糊画面、虚拟机预设的异常或不完整的阶段序列当作实机根因。T3 只证明越过本次观察点。

### 复建方法

用[上文](#在隔离副本复建)要求的独立 Linux 编译树和原始 #11 内存盘。挂载外部设备的环境不适合此实验。将本目录下的 overlay_m10.py、overlay_m11.py、overlay_m13.py 至 overlay_m15.py 和 verify_text.py 放进隔离副本的 /input，每次从内核树根运行。输入哈希不符时先核对来源和顺序。保留每一步的 Image 与 System.map，后续版本要用前一版校验输入。

**注意旧编译文件。** 优先从没有编过后续诊断版的 #11 副本开始。在已经编过 #M15 的目录覆盖旧源文件时，归档保留的修改时间可能早于 .o 文件。即使源码摘要正确，make 仍可能沿用后期对象。本次首次复建的 #M10、#M11、#M13 均意外含有 #M14 才引入的 `muyu_sample_kernfs`。在隔离副本中恢复经核对的 #11 输入并让受影响的源文件重新编译后，五版各三项摘要与留档一致。核对时逐版比较 Image、System.map 和 .config，不要用不一致的文件更新基准。

下列为 #M15 主分支的构建过程。

```bash
set -eu
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
for n in 10 11 13 14 15; do
    python3 -IB "/input/overlay_m$n.py"
    make olddefconfig
    make -j6 ramfs-input=/input/stock.cpio.xz Image
    cmp usr/initramfs_inc_data /input/stock.cpio.xz
    cmp arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dtb /input/sm8635-xiaomi-muyu.dtb
    mkdir "/input/result-$n"
    cp arch/arm64/boot/Image System.map .config "/input/result-$n/"
    sha256sum arch/arm64/boot/Image System.map .config
done
python3 -IB /input/verify_text.py /input/result-15
```

[verify_text.py](verify_text.py)只读指定目录中的 Image 与 System.map，核对直接调用、前四条机器码及三类已链接的运行时补丁范围。仅适合本机已审过的 ARM64 小端构建。它不能证明启动后代码未被覆盖。

#M12 使用另一份 #M11 编译树和单独生成的内存盘。辅助程序 [muyu-pivot.c](pivot/muyu-pivot.c) 在 PID 1 使用 pivot_root 并分离旧挂载，[ramfs.py](pivot/ramfs.py) 校验原始归档和二进制摘要后仅添加程序并替换 init 的末段。[root_probe.c](pivot/root_probe.c) 在虚拟机从第二个 CPU 观察 PID 1 的根目录。该程序只用于合成文件系统。

如需单独构建 #M12，使用已编好 #M11 的另一份副本。在 /input 放入 pivot 下的源码和 ramfs.py、overlay_m12.py 及原 #11 的 stock.cpio.xz。保留与主分支相同的构建环境变量。从该副本的内核树根目录运行，辅助程序仅供隔离实验，勿替换生产环境的 PID 1。

```bash
set -eu
gcc -Os -ffreestanding -fno-asynchronous-unwind-tables -fno-stack-protector -nostdlib -static -s -Wall -Wextra -Werror -isystem tools/include/nolibc -o /input/muyu-pivot /input/muyu-pivot.c
(cd /input && python3 -IB ramfs.py)
python3 -IB /input/overlay_m12.py
make olddefconfig
make -j6 ramfs-input=/input/pivot.cpio.xz Image
cmp usr/initramfs_inc_data /input/pivot.cpio.xz
```

### 隔离测试 #M15

新建隔离目录。准备原 RAM / 05 的 original.img、原 #11 的 production、对应的 muyu.dtb、RAM / 05 的 UniXNU.efi 和 #M15 的 Image。另需 [pack.py](../../uefi/pack.py)、[marker.py](../marker.py)、[verify_handoff.py](../verify_handoff.py)、[panel_boot.py](../phases/panel_boot.py)、[pack_m7.py](../phases/pack_m7.py)、[虚拟屏幕](../phases/)生成的 panel.efi、本目录的 compare_handoff.py 及 pack_m10.py 至 pack_m15.py。全部放在同一级目录。只从固定输入生成测试副本。在该测试目录用 QEMU 8.2.2 生成两份通用设备树。两者沿用原测试的 Cortex-A72 树，A710 对照只更换虚拟 CPU，可能提示缺少 EL2 虚拟计时器中断。

```bash
set -eu
export QEMU_EFI=/usr/share/qemu-efi-aarch64/QEMU_EFI.fd
python3 -B pack_m15.py
mv muyu-menu-ram.img ram05-m15.img
for level in el1 el2; do
    mode=off
    if [ "$level" = el2 ]; then mode=on; fi
    tree="virt-$level.dtb"
    qemu-system-aarch64 -M "virt,accel=tcg,acpi=on,virtualization=$mode,gic-version=3,dumpdtb=raw-$level.dtb" \
        -m 3072 -cpu cortex-a72 -bios "$QEMU_EFI" -display none -net none -no-reboot
    dtc -q -q -q -I dtb -O dtb -o "$tree" "raw-$level.dtb"
    fdtput -cp "$tree" /reserved-memory/screen@e3940000
    fdtput -t x "$tree" /reserved-memory '#address-cells' 2
    fdtput -t x "$tree" /reserved-memory '#size-cells' 2
    fdtput "$tree" /reserved-memory ranges
    fdtput -t x "$tree" /reserved-memory/screen@e3940000 reg 0 e3940000 0 1b01000
    fdtput "$tree" /reserved-memory/screen@e3940000 no-map
done
for mode in sample trap a710 el1 el2 unchanged; do
    timeout -k 5 80 python3 -Bu compare_handoff.py m15 "$mode" "result-$mode"
done
sha256sum ram05-m15.img
```

[对照测试](compare_handoff.py)在临时虚拟磁盘内存放合成样本，不输出修改过的 Android 启动镜像。sample 改动首条指令，验证 X0 能在 A1 前中止。trap 保留前四条，改动第五条，验证 T2、ESR、Code、pc 和 lr。a710、el1、el2 应观察到 /init。unchanged 保留原设备树，预期在虚拟机内存布局不一致处报错。除 unchanged 外，测试还将屏幕和 printk 与 QEMU 虚拟、物理地址读数及构建标识相互核对。所有 QEMU 测试都使用通用固件，无法代替小米实机测试。

## #M16、#M17 和 #M18 的读屏方法

从菜单倒计时开始拍摄，保留屏幕顶部两行黄色字和下方英文，直至画面切换。应用菜单、两行错误提示、15 秒倒计时和按键回 Fastboot 的操作不变。进入桌面后按[三项识别](../identify.py)核对新会话。

- [#M16](overlay_m16.py)检查 sysctl、kernfs 两段各 24 B。D 后是首次发现差异的阶段，mask 记录不一致的字。W5 表示前六次局部采样通过。实机随后在观察范围外的 sysctl_is_alias 中出错。
- [#M17](overlay_m17.py)检查 Image 偏移 `[0x3f8000, 0x408000)`。每块 64 B，先记录第一次差异的实际字和滚动校验值，再统计总块数和末块偏移。第一行 S、T 是 EFI 源和重定位后目标，第二行 `+起点..末块起点 N数量`。小字 sum 和四行十六进制只属于首块。N 的单位是块。D0 表示在源副本就已发现差异。实机见 D0 和 N0009。
- [#M18](overlay_m18.py)在 S、T 前增加 R、C。数字是十进制异常块数。小字 `M18 R`、`M18 C` 记录两次读到的 Image 地址、计数、首尾和首块校验值。不要把 S 当成入口最初收到的镜像地址。设备树和内存盘的引用不参与这两次取样。

| #M18 的记录 | 最早的观察结果和下一步 |
|---|---|
| R 非零 | 入口完成原参数检查，尚未复制 FAT 时已有差异。先核对原始装载位置、上游内存使用和入口自身的访问。不能仅凭 R 定责 |
| R 为零，C 非零 | 将范围缩到开始复制至目的区域清理缓存和屏障之后。复核源和目的区读数、写入及内存可见性 |
| R、C 都为零，D0 | FAT 复制完时的抽查与基准一致，Linux EFI stub 的源检查已不同。尚不能区分其间的固件、磁盘读取和 PE 装载 |
| D1–D9 | 比对下表的相邻取样点。记录原始小字，特别是 R、C 与 D 的首块校验值是否相同 |
| L0、L1 | `missing shim report` 表示入口记录缺失或字段不符。`incomplete record` 指 Linux 交接记录不完整。两个 L 码要结合小字区分 |
| W5–W9 | 只证明相应阶段的窗口通过，不能排除其他位置、时间点或被遮罩的运行时修改。R 或 C 有差异但之后读数正常时仍须保留完整记录 |

| 阶段 | #M17 和 #M18 采样点 |
|---|---|
| 0、1 | Linux EFI stub 调用内核重定位函数之前、成功返回后 |
| 2、3 | 已退出 EFI 启动服务、MMU 关闭后的原生入口 |
| 4、5 | start_kernel 开头、setup_arch 返回后。阶段 5 才依次报告前面的记录 |
| 6、7 | 解析启动参数前、调度器初始化前。#M16 无参数解析前的检查，其 6 对应这里的 7 |
| 8、9 | vfs_caches_init 前后。#M16 对应 7、8 |

[入口](m18-shim.inc)在已检查的 FAT 内固定偏移 0x26000 定位 Image。只写本镜像 .init.data 的两条 32 B 记录，偏移 0x1d58160、0x1d58180。[报告程序](m18-path.inc)检查记录，不按记录内的地址访问内存。R、C 与阶段 0–3 均逐字检查。阶段 4 起仅允许链接表中的 45 个 alternatives 和 5 个 jump label 字发生变化。[校验器](span_m17.py)重新解析运行时修改表及重定位，拒绝意外布局。没有对整个内核或内存进行完整性证明。

## 在隔离容器中从 #M15 继续复建

先按前文取得与固定输入一致的 #M15 编译树。把本目录的覆盖脚本、头文件、.inc 与 Python 工具放在 /input。每版保留匹配的 Image 和 System.map。两轮链接之间不要沿用前一版的校验表，PC 相对指令的操作数可能已变。以下命令在隔离的 ARM64 Linux 编译副本根目录中运行。每次选择一个新输出目录，禁止用于生产源树。

```bash
set -eu
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
for n in 16 17 18; do
    python3 -IB "/input/overlay_m$n.py"
    make olddefconfig
    out="/input/result-$n"
    mkdir "$out"
    if [ "$n" -gt 16 ]; then
        mkdir "$out/first"
        make -j6 ramfs-input=/input/stock.cpio.xz Image
        cp arch/arm64/boot/Image System.map "$out/first/"
        ref=arch/arm64/include/asm/m17-reference.inc
        python3 -B /input/span_m17.py generate "$out/first" --version "m$n" >"$ref.new"
        mv "$ref.new" "$ref"
    fi
    make -j6 ramfs-input=/input/stock.cpio.xz Image
    cmp usr/initramfs_inc_data /input/stock.cpio.xz
    cmp arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dtb /input/sm8635-xiaomi-muyu.dtb
    cp arch/arm64/boot/Image System.map .config "$out/"
    if [ "$n" -gt 16 ]; then
        cmp "$out/first/System.map" "$out/System.map"
        python3 -B /input/span_m17.py check "$out" --version "m$n"
    fi
    python3 -IB /input/verify_text.py "$out"
    python3 -IB /input/verify_text.py "$out" --sysctl
done
```

#M16 和 #M17 沿用原 RAM / 05 入口。#M18 另需一份[原始入口](../README.md)的独立构建目录，按原版链接步骤以 clang/LLD 18.1.3、锁定的 libfdt 和原 shim.ld 复建。确认原始 MuyuBoot.bin 符合 [shim_m18.py](shim_m18.py) 的摘要后，在该目录运行 `python3 -IB /input/shim_m18.py`，再按原步骤只重编入口。勿重新应用原版转换脚本。入口仍为 25,280 B，FD、FAT 位置不变。[打包程序](pack_m18.py)检查固件前的原入口、生产 Image、诊断 Image、符号表和逆替换结果。

## 两段独立的 QEMU 对照

沿用上文 #M15 的屏幕和两份 virt 树。每个版本用独立工作目录，放入本版 Image、System.map、原 RAM / 05 的 original.img、原 #11 的 production、通用菜单实验所需的 EFI 文件、marker.py、pack.py 和诊断 Python 工具。#M18 还需新编的 MuyuBoot.bin、[test_entry.py](../test_entry.py) 和可选的本地 base0.dtb。不要用 #M17 的 System.map 验证 #M18。

```bash
set -eu
export QEMU_EFI=/usr/share/qemu-efi-aarch64/QEMU_EFI.fd
python3 -B pack_m18.py
python3 -Bu test_entry.py --m18
mv muyu-menu-ram.img ram05-m18.img
for mode in raw copy loader absent a710 el1 el2 unchanged; do
    timeout -k 4 82 python3 -Bu compare_handoff.py m18 "$mode" "result-$mode"
done
sha256sum ram05-m18.img
```

第一段执行真实入口，在固件首条指令处停止。包括 base0 在内的 16 组通过。正常和故障两组检查完整 FD、FAT 并导出 path-clean.bin、path-alias.bin。第二段从通用 EFI 启动，复用这两组记录。[虚拟机对照](guest_m17.py)在临时 FAT 中模拟异常，未生成可刷的故障版镜像。

| 模式 | 已验证结果 |
|---|---|
| raw | 使用故障入口实测的 R、C，显示 R0001 C0001 D0 |
| copy | 合成正常 R 和异常 C，显示 R0000 C0001 D0 |
| loader | 使用正常 R、C，在虚拟盘改变两字，显示 R0000 C0000 D0 |
| absent | 两条记录均为空，显示 L0 |
| a710、el1、el2 | W5 至 W9，运行到尝试启动 /init |
| unchanged | 保留平板设备树，在虚拟内存映射边界按预期停止 |

三组 D0 分别检验同一处 +0x400180 的首块、原始字、日志和放大字符。没有在设备上制造这些故障。两段模拟未包含原厂引导程序和真实缓存时序。相关实测见[验证记录](../../../docs/validation.md)。

## #M18-C 只改变复制前的缓存处理

#M18 在平板上显示 R0000 C0010，D0 的 10 个异常块与 C 的范围和首块校验值相同。首次异常早于进入板级固件。详见[双系统进展](../../../docs/dualboot.md)。#M18-C 用于验证目标区缓存是否影响本次复制，保留 #M18 的所有检查。内核仍显示 `#M18`。区分两次实验需同时核对实际发送的镜像摘要。

[入口修改](shim_m18c.py)只把入口 +0xf4 的 FAT 复制调用改到 +0x2460，先对 [0xc8000000, 0xcbcd0000) 执行逐行清理和失效，再跳回原复制循环。两端有 `dsb sy`。步长来自 CTR_EL0，超过 64 KiB 则停止，未使用原设备树提供的地址。原 FD 复制路径、所有旧代码位置和栈顶不变。新增代码占用原入口填充区 60 B。入口仍为 25,280 B，最大单个栈帧 128 B，连续栈空间 0x3e24 B。不同于全局缓存操作，这里仅处理将被本次 FAT 覆盖的范围。

在包含已验证 #M18 入口的独立副本运行 `python3 -IB /input/shim_m18c.py`。用相同工具链和链接步骤只重编入口。另建工作目录，按前文准备原版 ram05-m18.img、对应的 System.map、通用虚拟机输入、Python 工具和新的 MuyuBoot.bin。确保输出文件尚不存在。以下测试不需要设备。

```bash
set -eu
export QEMU_EFI=/usr/share/qemu-efi-aarch64/QEMU_EFI.fd
python3 -B pack_m18c.py
python3 -Bu test_entry.py --m18c
cmp path-clean.bin path-preload.bin
mv muyu-menu-ram.img ram05-m18c.img
for mode in a710 el1 el2 raw copy loader absent unchanged; do
    timeout -k 4 82 python3 -Bu compare_handoff.py m18c "$mode" "result-c-$mode"
done
sha256sum ram05-m18c.img
```

[打包程序](pack_m18c.py)检查原件和入口的固定摘要，只接受调用点和新增例程内的改动，输出后逆向比较。与原 #M18 相比实测 57 个字节发生变化。17 组入口测试含 MAP 03、21 MiB 合成内存盘、已预填的目的内存和两侧 4 KiB 保护页。8 组后续虚拟启动重用实测的入口记录并检查 FAT 不变。QEMU 无法模拟小米引导程序遗留的缓存状态。上述实验只能验证执行路径、复制边界和诊断行为。[验证记录](../../../docs/validation.md)保留摘要和对照。

### #M18-C 首轮实机结果

实机发送镜像的 SHA-256 为 `984c1145bf45bef6ba8473e540d1fa08db0090dfddb2d32e4744aa8db6d2af9b`。屏幕显示 `C5 R0000 C0000 SBF540000 TBB600000`。新会话的内核日志显示两个 image 地址分别为 0xa83ac2c0、0xc8026000，W5 至 W9 均通过，T0 至 T3 均为 mismatch=0，C9 后启动 /init。桌面系统运行 #M18。保留 15 秒菜单、原错误提示及按键操作。复测和移除诊断后的结果见下节。实机菜单尚未启动 Android。见[验证记录](../../../docs/validation.md)。

## #M19 移除早期诊断

本版使用 [RAM / 04](../../uefi/) 的原菜单和固件。右下角显示 RAM / 04，保留 15 秒倒计时、两行错误详情和按住音量下返回 Fastboot。无 FDT 读数、R/C 表、黄色大字或诊断控制台。保留 #11 的日志设置，仍可能出现正常的内核日志。HyperOS 未开放。

1. 从 #11 生产源码、配置和构建输出建立隔离副本，目录为 `/tmp/<工作目录>/k19`。Ubuntu ARM64、GCC 和版本信息沿用 #11，`/input/stock.cpio.xz` 是与该构建匹配的压缩 initramfs。[overlay_m19.py](overlay_m19.py)核对 17 项输入，只增加 2 MiB 物理对齐、原生入口和独立版本。来自 Linux v6.1 的汇编保留 Red Hat 版权、作者和 GPL-2.0-only 声明。不要在宿主生产树执行。
2. 另建空目录，放入原 RAM / 04 的 `ram04.img`、`MuyuBoot.S`、`UniXNU.efi`、`unixnu.toml`、`muyu.dtb`、生产 Image 改名的 `production`、新建的 #M19 Image、[pack.py](../../uefi/pack.py)、[verify_stub.py](../../uefi/verify_stub.py)、[shim_m18c.py](shim_m18c.py) 和本版测试脚本。入口使用相同的复制前缓存处理，末尾对齐到 25,280 B。[打包程序](pack_m19.py)校验 RAM / 04 内偏移 0x25800、逆向恢复原件、读取 FAT 三个文件。输出 `ram04-m19.img` 仅供临时测试。
3. QEMU 使用 [virtual_panel.c](../phases/virtual_panel.c) 按[编译说明](../phases/README.md)重新嵌入 **RAM / 04** 的 UniXNU.efi。生成的 `panel.efi` 摘要 `63ef7cbbc81b5321cc02f66d031b76b197b6de1d847a60b3b0bec32d3612f68c`。放入 [marker.py](../marker.py)、[verify_handoff.py](../verify_handoff.py)、两份 virt 设备树和此虚拟屏幕。虚拟屏幕与通用树均不打入平板镜像。

```bash
# 独立 k19 目录内，overlay_m19.py 已置于 /input 下
python3 -IB /input/overlay_m19.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make olddefconfig
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
```

```bash
# 在上述独立打包和测试目录内
python3 -B shim_m19.py
clang --target=aarch64-linux-gnu -c Entry19.S -o boot19.o
llvm-objcopy -O binary --only-section=.text boot19.o MuyuBoot.bin
python3 -B pack_m19.py
ln -s ram04-m19.img muyu-menu-ram.img
python3 -Bu verify_stub.py
python3 -Bu entry_m19.py
for mode in el1 el2 a710 original; do
    timeout -k 5 78 python3 -Bu handoff_m19.py "$mode" "result-$mode"
done
```

[入口测试](entry_m19.py)在复制前及固件第一条指令处分别停止，核对寄存器、信箱、完整复制结果和左右保护页。[交接测试](handoff_m19.py)从同一镜像提取内存盘，用通用 EFI 驱动虚拟屏幕，核对菜单、退出通知、原生入口、早期 MMU 状态、虚实地址和三项内核标识。前三组仅在虚拟磁盘里替换内嵌硬件树，均观察到执行 /init 的日志。原硬件树对照在通用机型上按预期停止于 paging_init。QEMU 无法证明实机缓存状态或模拟完整小米固件。见[验证记录](../../../docs/validation.md)。

#M18-C 复测的所有诊断行与第一次相同。#M19 实机已从 RAM 菜单进入 Omarchy，版本、启动日志和 notes 摘要均匹配。其后进行的[合成数据保留测试](../../research/preserve/)只在虚拟机中使用上述测试材料，没有改变平板镜像。见[验证记录](../../../docs/validation.md)。
