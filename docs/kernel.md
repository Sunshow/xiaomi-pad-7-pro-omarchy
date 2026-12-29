# 从 8 GiB 设备树到本地 boot.img

> 本文记录 Linux 基线和原 #11 的构建。常驻 #M48 使用独立的[菜单与内核入口](../dualboot/native/)。不要直接用原基线产物覆盖当前启动分区。

这份记录针对国行 Xiaomi Pad 7 Pro，代号 `muyu`，SoC 为 SM8635。下文止于在构建机上生成文件。请先阅读 [验证范围](validation.md)，核对自己的内存布局、固件来源和救援条件。

## 启动路径与两个容易踩的坑

```mermaid
flowchart LR
  A["Slot B · Android boot v4"] --> B["Linux Image"]
  B --> C["内嵌 DTB · 8 GiB"]
  C --> D["内嵌 initramfs"]
  D --> E["内置 UFS · linux 分区"]
  E --> F["Btrfs @ · Omarchy"]
```

1. 测试机的高地址 RAM 到 `0xa00000000` 为止，右端不包含。上游 DTS 的末段从 `0x980000000` 开始，长度多写了 4 GiB。[第一个补丁](../patches/linux/01-muyu-8g-memory.patch) 把这段长度改为 `0x80000000`。**不能把这个值套用到其他内存版本。**
2. 原厂引导加载器曾拒绝替换了基础 DTB 的 vendor_boot。成功的组合保留了能被加载的原厂衍生 vendor_boot 和原厂 DTBO。上游第 0005 号补丁让 `setup_machine_fdt` 扫描 Image 中的 `__muyu_dtb_start`。所以必须先编 DTB，再编 `setup.o` 和 Image。只改末尾追加的 DTB 不会改变主扫描用的设备树。

## 准备干净的源码

在本仓库根目录使用 Bash、Git 和 Python 3。内核源码应放在区分大小写的文件系统上，`git am` 需要本地 Git 提交身份。以下命令面向全新的 `work/` 目录。

```bash
set -euo pipefail
mkdir -p work
git clone https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux.git work/base
git -C work/base checkout --detach 2e57354ea7e8cea6b31e34abcd940772f67a0893
git clone --depth 1 --branch v7.4-rc3 https://github.com/torvalds/linux.git work/linux
test "$(git -C work/linux rev-parse HEAD)" = aebb7274476403040d582c61478df8f4a7bf9cd3
git -C work/linux am "$PWD"/work/base/kernel/patches/*.patch
python3 scripts/check-patches.py --linux work/linux
for patch in "$PWD"/patches/linux/*.patch; do
    git -C work/linux apply --check "$patch"
    git -C work/linux apply "$patch"
done
```

检查器输出的 DTS 哈希应与[验证记录](validation.md)一致。路径中的 `work/linux` 为 Linux 源码树。下面把 initramfs 放在独立目录，避免构建材料混进内核源码。

## 构建环境与本地输入

实机基线为 ARM64 原生 GCC 13.3、Ubuntu 24.04 和上游的 [Dockerfile](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux/blob/2e57354ea7e8cea6b31e34abcd940772f67a0893/kernel/Dockerfile)。先审查 Dockerfile 及补丁，再用 ARM64 主机构建。容器只挂载本项目，无需连接平板。

准备 `inputs/firmware/`，内容必须来自自己有权使用的固件。测试机目录含根层的 ADSP/CDSP、GPU、电源管理固件、`ath12k/WCN7850/hw2.0/`、`qca/`、`nanosic/`，以及指向当前目录的 `qcom`、`sm8650` 符号链接。请结合上游固件清单检查完整性。不要将厂商文件、校准数据或生成的镜像上传到仓库。

```bash
docker build -t muyu-kernel-builder work/base/kernel
docker run --rm --network=none -i -v "$PWD:/work" -w /work muyu-kernel-builder bash -se <<'BUILD'
set -euo pipefail
test "$(uname -m)" = aarch64
test -s inputs/firmware/adsp.mdt
OUT=/work/build/initramfs FW_DIR=/work/inputs/firmware BUSYBOX=/bin/busybox scripts/build-initramfs.sh
/bin/busybox sh -n build/initramfs/init
cd work/linux
make defconfig
scripts/kconfig/merge_config.sh -Q -m .config ../base/kernel/muyu_slim.config
scripts/kconfig/merge_config.sh -m .config /work/configs/kernel-muyu-omarchy.config
scripts/config --set-str INITRAMFS_SOURCE /work/build/initramfs \
  --enable INITRAMFS_FORCE --enable CMDLINE_FORCE --disable CMDLINE_FROM_BOOTLOADER \
  --disable CMDLINE_EXTEND --disable DRM_SIMPLEDRM
make olddefconfig
for opt in FB_SIMPLE BTRFS_FS SCSI_UFS_QCOM INITRAMFS_FORCE CMDLINE_FORCE \
           USB_DWC3_DUAL_ROLE USB_XHCI_PLATFORM USB_HID USB_ROLE_SWITCH \
           PHY_QCOM_QMP_COMBO UCSI_PMIC_GLINK USB_CONFIGFS_ACM USB_CONFIGFS_NCM; do
    grep -Fx "CONFIG_$opt=y" .config
done
make -j"$(nproc)" qcom/sm8635-xiaomi-muyu.dtb
rm -f usr/initramfs_data.cpio usr/initramfs_inc_data usr/initramfs_data.o arch/arm64/kernel/setup.o
make -j"$(nproc)" Image
cp arch/arm64/boot/Image arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dtb System.map /work/build/
cd /work
python3 scripts/pack-boot.py build build/boot.img
BUILD
```

构建脚本要求新的 initramfs 输出目录。重建前把旧的 `build/` 移到独立位置。保留 `usr/initramfs_data.S`，清理生成文件时不要用同名前缀通配符。早期显示依赖 `FB_SIMPLE`，开启 `DRM_SIMPLEDRM` 会让该配置失效。

## 输出与依赖

[打包工具](../scripts/pack-boot.py) 检查 ARM64 Image 魔数、DTB 长度、机型、内存片段、SuperSpeed 字符串及内嵌 DTB 一致性。输出为 Android boot v4，原始 Image 后追加同一 DTB，外部 ramdisk 长度为零。文件按 4096 字节对齐，未扩大到分区大小。通过这些检查不能推断它在另一台机器上可启动。

[生产 initramfs](../scripts/build-initramfs.sh) 只在内置 UFS 控制器下查找名为 `linux` 的分区，挂载 Btrfs 的 `@` 子卷后切到 systemd。根文件系统还须提供对应的驱动固件、桌面、系统服务和独立配置的本地账号。[软件包清单](../configs/rootfs-packages.txt) 仅记录当时的选择，不能锁定滚动仓库版本。不要用通用 UEFI 启动包更新 Android 引导链。

构建脚本以 `mode=0755` 挂载 `/run`。切换到真实根时会保留该挂载。旧镜像可在已安装的 Linux 系统中[用 systemd-tmpfiles 修复权限](update.md)，无需重刷。

首次启动若 machine-id 为空且已建立 ACM，[一次性报告](../scripts/muyu-first-boot-report.sh) 会向连接的串口输出系统状态，请只连接可信主机。启动阶段另有 45 秒看门狗，找不到根分区时可能触发重启。此项目不提供通用 rootfs、解锁或刷写脚本。

[返回项目主页](../README.md)
