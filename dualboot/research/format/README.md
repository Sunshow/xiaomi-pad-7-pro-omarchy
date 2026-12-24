# 相同的启动标志能否确定 Android 的选择

[平板 #M25](../../diagnostic/modes/) 回报 args=1437 cmd=0801 cfg=4583，slotB=1 normal=0。这个组合不足以判断强制正常启动字段的值。这里用 9 组合成数据对照两个读取阶段。

1. 编译 [observed.c](observed.c)，复用平板实际使用的两个单行检查和模式标志算法。输入固定为 1,436 B 命令行文本和 865 B 合成配置。命令行长度另计末尾 NUL。这个对照没有模拟 EFI 原址保护和归档指纹。
2. 在无磁盘、无网络的 QEMU virt 中直接运行原厂 GKI 6.1.75。合成的两个归档、填充、配置和尾部共 22,337,604 B。测试 PID 1 读取 /proc/cmdline 与 /proc/bootconfig，调用 [Android 15 的判断函数](../args/)。没有运行 Android 初始化、挂载真实系统或使用平板的动态参数。

| 强制正常启动值的测试写法 | 原始 cfg | 单行检测到 1 | GKI 处理后 ForceNormalBoot |
|---|---|---|---|
| 数字 1 或双引号内的 1 | 0587 | 是 | 真 |
| 数字 0 | 0583 | 否 | 假 |
| 单引号内的 1 或 0 | 4583 | 否 | 分别为真、假 |
| 数字 1 或 0，行尾注释，另有独立键 | 4583 | 否 | 分别为真、假 |
| 数字 1 或 0，分号结束，另有独立键 | 4583 | 否 | 分别为真、假 |

九组均有单一 B 后缀。IsRecoveryMode() 为假时均选普通模块清单。为真时由 ForceNormalBoot 决定。不能由此反推平板的参数拼写或断言它会进入 Recovery。

## 复建

沿用[前一组隔离实验](../args/)的 ARM64 容器。在 /tmp 下新建名为 format25 的工作目录。将本目录的两份源文件、[磁盘隔离测试](../gki/)中的 diskless.py、init.c、经过核验的本地 gki.raw、[模式实验](../args/)中的 modes.py、[虚拟机入口](../choice/)的 prepare.py、[参考测试](../check_slot_consumers.py) 和本地已核实版本的 first_stage_init.cpp、boot_config.cpp 放在一起。再复制 [measure.h](../../diagnostic/inplace/measure.h)、[parts.h](../../diagnostic/ramdisk/parts.h)、[flags.h](../../diagnostic/modes/flags.h)。使用 Ubuntu ARM64 的 GCC、G++、ASan、UBSan、lz4 和 QEMU 8.2.2。compare.py 会先验证输入摘要。

~~~bash
set -eo pipefail
python3 -Bu compare.py | tee format.log
grep -h '^MUYU-' results/*.log
~~~

原始测试结果只留本机。见[验证记录](../../../docs/validation.md)。

## Linux XBC 交叉检查

在同一目录放入 [summary.h 和 test_summary.c](../../diagnostic/xbc/) 及本目录的 check_summary.py。reference 为修改前的 Linux 源码副本，包含 tools/bootconfig/include、include 和 lib/bootconfig.c。原始解析器 SHA-256 为 3beca22f4786e2352d7f89b0b644a324f62dcaf653f9b0d66df5bca093cd40b4。

~~~bash
set -euo pipefail
flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all -isystem reference/tools/bootconfig/include)
gcc -Wall -Wextra -Werror "${flags[@]}" -c test_summary.c -o summary.o
gcc "${flags[@]}" summary.o reference/lib/bootconfig.c -o summary
./summary
python3 -B check_summary.py | tee xbc.log
~~~

21 组分类与边界检查通过。9 组原厂 GKI 对照均一致。合成样本使用 muyu-lab，XBC 为 18a11 或 18a12。平板 [#M26](../../diagnostic/xbc/) 识别到 qcom，因此另有 0x1000 位。测试只比较固定样本和上述字段，不能据此断言不同版本内核在所有语法上相同。
