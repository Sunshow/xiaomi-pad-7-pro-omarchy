# #M20 记录原厂数据位置与板级 EFI 保留区

2026-12-24，8 GiB muyu。[验证记录](../../../docs/validation.md)。默认启动 Omarchy，菜单为 RAM / 04，HyperOS 仍锁定。原厂设备树与内存盘没有被复制或改写为另一组参数。这里的几何检查仅用于诊断。

## 从 #M19 的离线副本构建

只使用[已经复现的 #M19](../native/)和 [RAM / 04 的隔离构建环境](../../uefi/)。在设备、网络和主机挂载均不可用的临时容器里操作。沿用原压缩包和项目的版本锁定。脚本拒绝错误输入，不自动下载或向设备发送任何内容。

1. 从干净的 RAM / 04 构建得到 `/test/SILICIUM_UEFI.fd` 和 `UniXNU.efi`，将前者另存为 `ram04.fd`。核对基线后，在同一临时构建环境重建固件。仅改板级内存表。把本目录的 `reserve.py` 放在 `/test`。
2. 入口另需 `Entry19.S`、上级目录的 `inspect.c`、`runtime.c`、`shim.ld`，以及本目录的 `layout.c`、`shim_m20.py` 和 `link20.sh`，都复制到 `/test`。生成的汇编和链接脚本仅存于临时环境。

```bash
cd /test
cp SILICIUM_UEFI.fd ram04.fd
python3 -IB reserve.py
source /test/env.sh
cd /project
export SOURCE_DATE_EPOCH=1797984000
build -n 10 -p Platforms/Xiaomi/muyuPkg/muyu.dsc -a AARCH64 -b RELEASE -t CLANGPDB \
  -D BUILDID_STRING=muyu -D MEMORY_PROTECTION=TRUE -D SHIP_MODE=FALSE \
  -D ENABLE_SECUREBOOT=0 -D FD_BASE=0xB0100000 -D FD_SIZE=0x300000 -D FD_BLOCKS=0x300
d=Build/muyuPkg/RELEASE_CLANGPDB
cmp /test/UniXNU.efi "$d/AARCH64/UniXNU.efi"
cp "$d/FV/SILICIUM_UEFI.fd" /test/
cd /test
python3 -B -c 'from pack import verify_volume; verify_volume()'
bash link20.sh
```

3. 内核用独立的 Linux 构建容器。在 `/tmp` 下面的空白目录复制一份已构建 #M19 的源码和输出，命名为 `k20`。保留 #M19 的构建日期、工具链、配置、构建标识与生产 cpio。把 `overlay_m20.py` 放到 `/input` 下面的独立目录，以下以 `/input/m20` 为例。

```bash
cd k20
python3 -IB /input/m20/overlay_m20.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
sha256sum .config System.map arch/arm64/boot/Image
```

4. 在第三个空目录放入 `ram04-m19.img`、`Entry20.bin`、新固件、内核 `Image`、原菜单 `UniXNU.efi`、`unixnu.toml`、`muyu.dtb`。脚本依赖 `pack.py`、`pack_m19.py`、`handoff_m19.py`、`verify_handoff.py` 及其 `marker.py`，另需[合成数据实验](../../research/preserve/)的 `simulate.py`。准备该实验的 `reserved.efi`、`preserve-el1.dtb` 和 `preserve-el2.dtb`，以及 #M19 使用的 `panel.efi`、`virt-el1.dtb` 和 `virt-el2.dtb`。复制本目录的打包和两组测试脚本，使用同目录 Python 模块。

```bash
python3 -B pack_m20.py
python3 -B entry_m20.py
for level in el1 el2 a710 control original; do
  python3 -B handoff_m20.py "$level" "run-$level"
done
```

## 如何解读

- `entry_m20.py` 执行实机入口，在第一条板级指令前停住。仅在复制后的 FAT 中写入 15 个字，要求 Linux 内置模板标记一致、后面 23 个字全空。其余字节、固件、邮箱、两侧保护页和输入指针都有对照。
- `handoff_m20.py` 用通用 EFI 接上一步的合成报告。在 EL1、EL2 和 A710 三组中申请 32 MiB。control 不申请，original 直接用原板级树，在虚拟机的 paging_init 处遇到预期的不适配。两段模拟之间未执行小米固件。
- 实机 `status` 按低字节到高字节依次对应树、内存盘、树内槽、命令行槽、bootconfig 槽、合并结果、MAP 和内存盘整 MiB 数。`flags` 的位 0 至 7 依次表示输入镜像覆盖试验区、基础检查失败、树占用试验区、内存盘占用试验区、长度超界、非双 64 位地址、后缀来源不符合预期、引用扫描未完成。
- `refs` 只对大端 32 位数值做范围计数，排除 `/chosen/linux,initrd-start` 和 `linux,initrd-end`。范围依次为原树、原内存盘、0xc6000000 开始的 32 MiB。不会跟随这些数值读取内存。[references.py](references.py) 只接受四份本机静态合成树的摘要。按本机 B 备份 vendor_boot 的 4 个 FDT 顺序命名为 `base0.dtb` 至 `base3.dtb`，提取唯一的 DTBO 条目为 `overlay.dtbo`。不发布固件和设备树。

```bash
mkdir merged
for i in 0 1 2 3; do
  fdtoverlay -i "base$i.dtb" -o "merged/merged$i.dtb" overlay.dtbo
done
python3 -IB references.py merged
```

`EFI types` 为类型位图，1 表示 type 0。`checked=45464920` 表示已走完最终描述符扫描。即使 32 MiB 全部保留，也没有说明数据处于其中。#M20 对应的实机数据实际位于 0xb68b0000 至 0xb8000000 之间。
