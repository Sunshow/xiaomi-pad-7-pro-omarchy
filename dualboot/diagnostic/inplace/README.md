# #M21 在原位置保护原厂设备树和内存盘

8 GiB muyu，临时 15 秒菜单，默认 Omarchy。只比较进入菜单前和 Linux 退出 EFI 后的两份 CRC32。不会复制启动参数、替换后缀或启动 Android。见[验证记录](../../../docs/validation.md)。

## 离线复建

先完成 [#M20](../staging/) 的隔离构建。使用建好的环境副本，保留其原始 Image 和 `ram04-m20.img`。不要修改生产树。以下命令均在无网络、无挂载和设备透传的临时 ARM64 Linux 容器内执行。

1. 在 #M20 的板级构建副本 `/test` 加入 `reserve21.py`、`shim_m21.py`、`measure.h`，保留 #M20 的全部输入。先运行 `python3 -IB reserve21.py`。按 #M20 的步骤从 `source /test/env.sh` 到 `verify_volume()` 重建板级固件并核对菜单。回到 `/test`，运行下列两条命令。

```bash
python3 -IB shim_m21.py
bash link21.sh
```

2. 在独立的内核环境，把构建好的 k20 复制成同级 k21。把 `overlay_m21.py` 和 `measure.h` 放入同一目录，例如 `/input/m21`。

```bash
cd k21
python3 -IB /input/m21/overlay_m21.py
header=include/generated/compile.h
KBUILD_BUILD_USER=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_BY/ {print $2}' "$header")
KBUILD_BUILD_HOST=$(awk -F'"' '$2 && $1 ~ /LINUX_COMPILE_HOST/ {print $2}' "$header")
test -n "$KBUILD_BUILD_USER" && test -n "$KBUILD_BUILD_HOST" || exit 1
export KBUILD_BUILD_USER KBUILD_BUILD_HOST
make -j6 ramfs-input=/input/stock.cpio.xz Image
cmp usr/initramfs_inc_data /input/stock.cpio.xz
cmp .config ../k20/.config
sha256sum arch/arm64/boot/Image System.map
```

3. 在 #M20 的模拟环境副本中放入新 Image、`Entry21.bin`、`SILICIUM_UEFI.fd` 和本目录的打包与测试脚本。保留 #M20 的打包脚本及其依赖、`ram04-m20.img`、两份 virt 树、原始菜单、panel.efi 和 [reserved_panel.c](../../research/preserve/reserved_panel.c)。下列 no-map 只用于虚拟设备树。

```bash
sed 's/0xc6000000ULL/0xb6000000ULL/' reserved_panel.c >panel21.c
inc=/project/Mu_Basecore/MdePkg/Include
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin -fshort-wchar \
  -I"$inc" -I"$inc/AArch64" -c panel21.c -o panel21.obj
lld-link /machine:arm64 /subsystem:efi_application /entry:Panel /timestamp:0 /nodefaultlib /out:reserved.efi panel21.obj
for t in el1 el2; do
  cp "virt-$t.dtb" "inplace-$t.dtb"
  node=/reserved-memory/staging@b6000000
  fdtput -c "inplace-$t.dtb" "$node"
  fdtput -t x "inplace-$t.dtb" "$node" reg 0 b6000000 0 02000000
  fdtput "inplace-$t.dtb" "$node" no-map
done
python3 -B pack_m21.py
python3 -B entry_m21.py
for mode in el1 el2 a710 flip-dt flip-rd control original; do
  python3 -B handoff_m21.py "$mode" "v-$mode"
done
```

入口在第一条板级指令处停住。第二段使用通用 EFI，16 组入口试验与 7 组交接不能替代板级固件的实测。正常三组两份校验均一致。flip-dt 和 flip-rd 各翻转一个合成缓冲区的末字节，对应校验必须失败。control 没有预留，不读取这两份数据。original 沿用板级树，虚拟机预期在 paging_init 处停止。

`cells` 第三组仍扫描 0xc6000000 开始的旧试验区，板级固件实际预留已移至 0xb6000000。`flags` 位 8 表示原址检查条件未满足。`checked=0` 表示没有执行复读，不能解释成数据发生变化。详见[验证记录](../../../docs/validation.md)。
