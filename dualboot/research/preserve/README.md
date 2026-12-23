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
