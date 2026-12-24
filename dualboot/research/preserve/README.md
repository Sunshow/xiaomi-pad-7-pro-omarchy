# RAM / 05 启动数据保护实验

仅供 QEMU virt 测试。这个程序没有 Android boot 头，拒绝普通设备树。不能用于平板。它先复制合成输入，修正内存盘起止地址，再调用原 RAM / 05 入口。虚拟机在板级固件的第一条指令停住。对照组直接进入原入口。见[实验范围](../../../docs/dualboot.md)。

在无网络及设备透传的 ARM64 Linux 测试目录准备下列内容。

- 当前目录的 [start.S](start.S)、[stage.c](stage.c)、[build.sh](build.sh)、[simulate.py](simulate.py)。
- 上一级的 reference.img 为原始 RAM / 05，摘要由程序检查。上一级的 diagnostic 目录包含原始 [inspect.c](../../diagnostic/inspect.c)、[runtime.c](../../diagnostic/runtime.c)、[shim.ld](../../diagnostic/shim.ld)。
- 需 Clang、LLD、LLVM 工具、Python 3、dtc 和 qemu-system-aarch64。按 [sources.lock](../../uefi/sources.lock) 在 /project 准备 Mu Basecore 与同版 libfdt 源码。保留 [libfdt 许可](../../diagnostic/NOTICE.libfdt)。

```bash
set -eu
bash build.sh
python3 -IBu simulate.py
```

测试程序使用模拟内存中的 32 MiB，最多容纳 2 MiB 的树和 30 MiB 的内存盘。仅处理合成树中已知的两个 64 位地址，保留原始 B 后缀。正常组逐字节核验树和内存盘，异常组检查停机点和空邮箱。原固件仍把这 32 MiB 当作可用堆，完整固件运行后可能覆盖它。用于检查保留区的试验内存表只在单独的编译测试中出现。未把它与本程序或已验证的生产内核链接。

## 使用 #M19 入口和独立的通用 EFI 客户机

第一段使用上面的原实验目录，另在上级准备 `ram04-m19.img`。传 `--m19` 会核对入口、FAT 和测试程序的固定摘要。此版本没有 RAM / 05 的诊断字段，因此改为比对复制后的整个 FAT。包含不保护的覆盖对照、五组有效布局和九组拒绝。仅从「邮箱和固件」的有效样本导出检查后的合成树与内存盘。输出文件必须位于新的空测试目录中，已经存在时拒绝覆盖。树中两个内存盘地址已指向保留区，bootconfig 保持合成的 B。

```bash
bash build.sh
python3 -IBu simulate.py
python3 -IBu simulate.py --m19
sha256sum synthetic.dtb synthetic.initrd
```

第二段在[独立 #M19 测试目录](../../diagnostic/native/)操作。将上一步的 `synthetic.dtb` 和 `synthetic.initrd` 放入该目录。另放入 [reserved_panel.c](reserved_panel.c)、[through_efi.py](through_efi.py)、[virtual_panel.c](../../diagnostic/phases/virtual_panel.c) 和 [handoff_m19.py](../../diagnostic/native/handoff_m19.py) 及其依赖。使用相同的 RAM / 04 UniXNU.efi、通用 EFI、MdePkg 头文件和两份测试用虚拟机树。全程用模拟内存和只读虚拟盘，无设备透传。

```bash
set -eu
clang --target=aarch64-windows-msvc -Oz -Wall -Wextra -Werror -ffreestanding -fno-builtin -fshort-wchar \
  -I"$MDE_INCLUDE" -I"$MDE_INCLUDE/AArch64" -c reserved_panel.c -o reserved.obj
lld-link /machine:arm64 /subsystem:efi_application /entry:Panel /timestamp:0 /nodefaultlib /out:reserved.efi reserved.obj
for t in el1 el2; do
    cp "virt-$t.dtb" "preserve-$t.dtb"
    n=/reserved-memory/staging@c6000000
    fdtput -c "preserve-$t.dtb" "$n"
    fdtput -t x "preserve-$t.dtb" "$n" reg 0 c6000000 0 02000000
    fdtput "preserve-$t.dtb" "$n" no-map
done
for mode in el1 el2 a710; do
    timeout -k 5 78 python3 -Bu through_efi.py "$mode" "staged-$mode"
done
```

通用 EFI 的虚拟屏幕程序在 0xc6000000 起申请 8,192 页保留内存，再尝试分别申请首尾页，两个请求均应失败。成功标记放在与合成树及内存盘分离的单页内。虚拟机专用 Linux 设备树也明确将试验区设为 no-map。等待 Linux 日志出现 `Run /init as init process` 后暂停客户机，核对标记和两个完整缓冲区。三个模式均通过。试验没有让 Android 解释这些数据，也未把数据作为 Linux 的启动参数。两次模拟之间没有执行真实板级固件，仍需核实真实分配与地址引用。见[验证记录](../../../docs/validation.md)。

## 后续实机证据

[#M20](../../diagnostic/staging/) 实测 EFI 在 0xc6000000 预留了 32 MiB。原厂参数实际位于另一段内存。上面的合成示例仍只用于虚拟机，未将复制代码加入实机镜像。见[验证记录](../../../docs/validation.md)。
