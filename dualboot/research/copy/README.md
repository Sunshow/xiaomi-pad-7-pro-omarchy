# 用独立副本验证 Android 启动参数

[上一组](../stage/)只会替换一个预生成的尾部。本实验把微型合成归档放大到已知的内存盘布局，再由 [EFI 程序](provide.inc)在运行时读出唯一槽后缀的位置。原始 B 缓冲区和目标区不得重叠。目标区前 22,336,719 B 必须逐字节一致，随后为 865 B 配置和 20 B 尾部。只改副本中的槽字母和小端加和，允许借位影响多个校验字节。原树和原配置再次逐字节比较，整份 B 输入复核 CRC。CRC 用于发现意外变化，不能证明来源。

[record.h](record.h) 只接受有限的扁平单值写法。遇到重复、注释、数组、同名父子节点、非预期模式、别名或不合规尺寸，就不给出目标。即使通过，也不能据此认定 Android 能安全启动。虚拟菜单仍只接受指定 Ubuntu EDK II、合成归档和整棵已核对的虚拟树。这里不解析平板的物理地址或系统分区。

## 怎样重现

沿用[错误返回实验](../unwind/)的隔离容器和工作目录 dual，需要 vm-unwind/normal/dual、vm-unwind/abort/dual、recovery.py、format25/reference 和 format25/summary.h。将本目录的 C、头文件、inc 和 Python 文件放进同一目录。所有测试只用合成参数，不传入设备数据。新建空的 vm-copy 目录后分别执行各组一次。

~~~bash
set -euo pipefail
inc=format25/reference/tools/bootconfig/include
ccflags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all -isystem "$inc")
gcc -Wall -Wextra -Werror "${ccflags[@]}" -c unit.c -o unit.o
gcc "${ccflags[@]}" unit.o format25/reference/lib/bootconfig.c -o check-record
python3 -B vectors.py | ./check-record
for group in base spaces order abort array duplicate comment mode recovery cmd dt gap sum; do
    python3 -Bu trial.py "$group"
done
~~~

321 组输入中 260 组通过逐字节对照和两次 Linux XBC 解析，另 61 组拒绝。三种写法经过原厂 GKI、隔离测试 PID 1 的 Android 15 读取函数，均为 cfg=a early=a later=a current=a active=b sources=1。QMP 复位后默认菜单截图一致，15 秒后进入 #M23 的 /init。九个反例在加载前拒绝，一个模拟子程序异常返回并清理资源，之后都能手动进 Linux。

active=b 来自内存中的 Boot Control 测试数据。没有实际 Android 用户态、厂商服务或磁盘写入。实验未验证硬件接管和真实下次开机目标。见[验证记录](../../../docs/validation.md)。
