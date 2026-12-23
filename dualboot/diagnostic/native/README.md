# RAM / 05 从 EFI 进入 Linux 的诊断

**实机结论**　#M8 最后显示 9，随后出现小米标志，进入生产 #11。菜单已把控制权交给 Linux，当前不能用菜单替换 boot_b。#M9 和 #M11 实测均回到原系统。#M13 的录像证实了内核 panic，最后黄色标记 A7。详见[实机记录](../../../docs/dualboot.md)。**#M15 仅在虚拟机验证。**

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
| [#M15](overlay_m15.py) | 增加物理起点、四条读数与 arm64 异常指令回读。若采样不匹配就停止诊断启动 | 正常、采样差异和异常三种虚拟机情形都已验证。[实机测试](../../../docs/validation.md)尚未进行 |

### 如何读屏

- A7 表示 arch_cpu_finalize_init 已返回。其后还有 vfs_caches_init、mnt_init、sysfs_init 等步骤。字母代表已通过的观察点。
- T0 在 setup_arch 之后，T1 在 A7 之后，T2、T3 分别在 vfs_caches_init 前后。X 后的数字表示同一采样阶段有差异。mismatch 自最低位起，每位表示一个 32 位字。预期值依次为 `d503233f a9be7bfd 910003fd a90153f3`。
- 若显示 X，保留 `base=` 和 `words=`。若显示异常，保留 ESR、Code、pc、lr 和调用栈。Code 行括号内是 arm64 用安全读取接口从异常 PC 位置取到的字。只能证明从数据侧读到了什么。若采样一致仍发生异常，还需核查采样与取指的时间差、指令缓存及实际映射。
- 只有早期内核态未处理异常且 PC 落在内核正文范围内才增加 Code 行。原来的异常处理和 panic 仍然有效。引导显示只用于本地诊断，未改变生产设备的调试设置。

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
