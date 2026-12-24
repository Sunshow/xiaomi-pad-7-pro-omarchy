# 原厂 GKI 的启动参数和中断恢复测试

仅适用于[虚拟机菜单实验](../choice/)。执行前在已经构建成功的 dual 目录中加入此处源码、[runtime.c](../../diagnostic/runtime.c) 和 Android 15 [first_stage_init.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/init/first_stage_init.cpp)。要求与槽位测试相同的配置、编译器和参考源码。使用固定版本的 fdtput、fdtget 和 Mu Basecore 中的 [libfdt](../../diagnostic/NOTICE.libfdt)。保持主机设备和网络隔离，虚拟机中仍用合成参数和自建的 /init。

~~~bash
set -euo pipefail
export SOURCE_DATE_EPOCH=1797986544 TZ=UTC
for c in replace empty forward charger cfgforce cfgcharge clash emptycharge emptyplain emptyclash; do
    python3 -B modes.py "$c"
done
python3 -B modes.py --verify
python3 -B interrupted.py
python3 -B build_gate.py
for c in plain clash charger duplicate; do
    python3 -B guarded.py "$c"
done
~~~

- modes.py 让原厂内核实际读入合成设备树和 bootconfig。PID 1 读取 /proc/cmdline 和 /proc/bootconfig，然后运行固定版本的 Android 15 模式判断函数。normal 和 recovery 分别对应 IsRecoveryMode() 返回假和真的两种假设，0、1、2 依次表示普通、Recovery、充电。未做真实挂载或测试电源管理。
- interrupted.py 观察到 GKI 读完启动配置即暂停虚拟机，在串口还未打印运行 /init 时请求 QMP 复位。检查第二次菜单截图、15 秒倒计时和 #M23 /init。该测试不模拟小米引导程序。
- gate.c 只接受两种已知的虚拟机命令行和唯一一份合成 A 配置。它核对树结构、/chosen 中的唯一 bootargs、尾部长度、校验和及完整的合成配置。guarded.py 在应用加载 GKI 前执行检查。冲突后缀、充电和重复配置应返回菜单并允许手动选择 Linux。人为构造的重复行带有效校验和。这是一项严格限定输入的对照测试，不能判断真实平板的启动参数是否安全。
- 源码中的固定摘要和生成目录名对应本机已验证的构建。更改环境后应重新核对全部输入。禁止以测试结果为由替换平板启动分区。见[双系统进展](../../../docs/dualboot.md)。
