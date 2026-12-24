# 设备树与 EFI 同时提供内存盘时，原厂 GKI 用哪一份

**结论只适用于本机版本的 GKI 和这组 QEMU 输入。** EFI 可以报告加载成功，内核仍采用设备树指向的旧内存盘。下轮研究优先验证启动前准备完整目标、复核两份数据，再把设备树副本中的两个指针指向同一目标。平板的 [#M27](../../diagnostic/shadow/) 只做 Linux 侧副本诊断，不运行这里的代码。

## 对照结果

以[独立副本实验](../copy/)的合成内存盘为基准，使用虚拟树、原厂内核、测试 PID 1、只读虚拟 FAT 和内存中的 Boot Control 测试数据。B 对应原始输入，A 对应新的独立副本。所有正常到达 PID 1 的场景都用 Android 15 的读取函数检查早期及后期结果。下一次活动槽固定模拟为 B。

| 场景 | 观察结果 |
|---|---|
| dt-only、efi-only | 只有树中原指针时使用 B，只有 EFI 提供的内存盘时使用 A |
| stale、reserved | 树中原 B 指针和 EFI 的 A 同时存在，即使将 B 内存标为保留，最终也用 B |
| clean、protected | 用 libfdt 在树副本中把两条旧属性标为 FDT_NOP，EFI 提供 A，两组都用 A |
| wrong | 预期长度偏差 1 B，在调用原厂内核前返回菜单 |
| query、read | 在移除旧指针的实验中使 EFI 查询或读取失败。内核仍退出 EFI 启动服务，无法挂载根文件系统，发生 VFS panic。**必须由 QMP 外部复位**，没有自动回菜单 |
| direct | 在启动前准备好目标，更新树副本的地址，不再登记另一份内存盘，内核使用 A |
| size-fail、read-fail、bad-copy、bad-bounds、after-tree | 在启动前分别模拟长度查询失败、读取失败、目标字节错误、旧边界不匹配、替换树后中止。都恢复资源并返回菜单，手动进入 Linux |
| audit4、audit8 | 保留整个 32 MiB 原始窗口，用 4 B 或 8 B 字段表示地址。QMP 在启动 GKI 之前逐字节比对原树、树副本、两份各 22,337,604 B 的内存盘，均与独立计算结果相符。内核都采用 A |

17 组中，6 组最终使用 A，3 组使用 B，6 组未执行 GKI，两组刻意复现崩溃。所有场景最终由测试程序核实进入 #M23 的 /init。需要外部复位的场景不能算作菜单自行恢复。实机是否能冷启动、启动 HyperOS 后是否写表或保留 B 为下次目标，均未验证。

## 代码与边界

- [priority.py](priority.py) 固定原始 B 地址和虚拟机输入，分别使用 EFI 加载数据和保留内存。所有物理地址均在断网虚拟机内分配。不要将这些地址或二进制用于平板。
- [detach.c](detach.c) 只读取已提供的内存范围。用 libfdt 核对完整的 v17 树、唯一 chosen、等宽地址、已知旧边界和无重叠的缓冲区。在副本将旧记录替换成 FDT_NOP 后复核两条属性均不存在。[clean.py](clean.py) 和 [refusal.py](refusal.py) 分别验证正常处理与读取失败。
- [retarget.c](retarget.c) 重用边界检查，重新复制原树，按原字宽替换两个数值，拒绝截断、溢出和重叠。复核除此以外的每个字节。[direct.inc](direct.inc) 在调用 StartImage 前完成 EFI 页分配、构造和整份虚拟目标的 CRC 对照。只装入设备树副本。原始树和 B 数据均保留。错误返回时先恢复原表，再释放内存。
- [qmp.py](qmp.py) 的测试程序在子程序接管前暂停，QMP 读回并比对四个范围，再向虚拟键盘发空格继续。测试会话只使用合成数据。
- 页分配、虚拟地址上限、内存窗口和合成目标的参考值针对该 QEMU 实验。目前不能据此推出板级可用内存、厂商内核所有驱动的行为、真实 Android 的挂载结果或 GPT 写入情况。

## 隔离复建

沿用 [copy](../copy/) 的 dual 目录，需要其中 vm-copy/base/dual 和 recovery.py、vectors.py。将本目录的 Python 脚本和 direct.inc 放到 dual 下。新建 dual/dt-lib，里面放 compile.sh、detach.c、retarget.c、minimal 目录和 [runtime.c](../../diagnostic/runtime.c)。libfdt 来自锁定的 Mu Basecore 源树，编译前核对源文件摘要，保留 [BSD 许可](../../diagnostic/NOTICE.libfdt)。test_detach.c 放 dual 下。四份静态合并树的 SHA-256 应与 [references.py](../../diagnostic/staging/references.py) 相符。

~~~bash
set -euo pipefail
mkdir vm-route
(cd dt-lib && bash compile.sh)
gcc -Wall -Wextra -Werror -O1 -fsanitize=address,undefined -fno-sanitize-recover=all \
    test_detach.c dt-lib/{detach,retarget}.c -lfdt -o test_pairs
./test_pairs ../test20/trees/merged{0,1,2,3}.dtb
run_virtual_cases() {
    local script="$1"
    shift
    for label in "$@"; do
        python3 -Bu "$script.py" "$label" | tee "vm-route/$label.log"
    done
}
run_virtual_cases priority stale reserved dt-only efi-only
run_virtual_cases clean clean protected wrong
run_virtual_cases refusal query read
run_virtual_cases direct direct size-fail read-fail bad-copy bad-bounds after-tree
run_virtual_cases qmp audit4 audit8
python3 -IB verify.py vm-route
~~~

失败样本、指令输出和校验记录仅保存在本机。厂商归档、固件和构建产物只留本机。
