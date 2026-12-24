# Android 第一阶段怎样选槽

只在隔离的 ARM64 QEMU 中使用。内核是本机已有的原厂 GKI 6.1.75，PID 1 是 [main.cc](main.cc) 和指定版本的参考函数组成的测试程序。模块、Recovery 和挂载表路径用空文件模拟。没有执行 Android init、厂商 HAL 或模块，没有挂载 Android 系统。无网络，无真实磁盘或 USB 设备透传。

## 12 组第一阶段实验

[stage.py](stage.py) 复用 Android 15 r1 的读取逻辑。最初 9 组假定属性来自启动配置，已另存至 assumed，不能作为结论。修订版按 [property_service.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/init/property_service.cpp) 顺序调用三个导入函数，模拟只读属性首次赋值生效。参考服务的两个槽标志为 0x72、0x67，活动槽始终为 B。测试核对 19 条 slotselect 规则和 8 个不同的逻辑分区名，实际设备映射尚需另验。

| 场景 | 模块与 fstab 或选槽结果 |
|---|---|
| profile | force=0，没有 Recovery 标志文件，选普通模块和 first_stage_ramdisk/fstab.qcom |
| system-recovery、sbin-only | 前者两处均判断为 Recovery。后者仍选普通模块，挂载表路径为 /etc/recovery.fstab |
| charger、missing-fstab | 充电模式缺少专门模块清单时回退普通清单。找不到 fstab 时返回空路径 |
| a、a-agree | 配置为 A，命令行未指定或也为 A，早期、后期、模拟服务均为 A |
| a-cmd、b-cmd | 配置和命令行相反。早期跟随配置，后期和模拟服务跟随命令行 |
| a-dt、a-both | 设备树提供 B 时，早期、后期和模拟服务均为 B，即使命令行和配置均为 A |
| a-property | 早期取 A。导入前模拟已有 B 属性，后期服务得到 B |

init 的 IsRecoveryMode 只查 /system/bin/recovery，fs_mgr 的 InRecovery 还查 /sbin/recovery。GetFstabPath 只返回候选路径。实际挂载还要核实设备树挂载表、快照、super 映射、驱动和服务行为。

## 5 组菜单实验

[menu.py](menu.py) 限定一份虚拟设备树和合成的 B 配置尾部。成功组在 EFI 提供的另一块缓冲区使用预生成的 A 样本。只改合成数据中的一个后缀字母及相应加和字节。原 B 尾部和虚拟树在复制前后均逐字节一致。GKI 解析后测试程序报告 `cfg=a early=a later=a current=a active=b sources=1`。QMP 复位后重见同一 15 秒菜单，默认到 Linux #M23 的 /init。

命令行、设备树、重复后缀、充电四组输入均不匹配，加载 GKI 前返回菜单，停止倒计时，可手选 Omarchy。这是对固定样本的逐字节检查，没有实现可接受真实 Android 参数的通用加载器。不得把实验固件装上平板。

## 复建

先按[双选](../choice/)和[模式实验](../args/)准备容器内 /tmp 下的 dual。把 menu.py 放在 dual，另建空目录 dual/stage26，放入 stage.py、main.cc、[init.c 与 diskless.py](../gki/)、本机 gki.raw、[consumer.cc](../choice/consumer.cc)、[check_slot_consumers.py 及其四个输入](../check_slot_consumers.py)。另放入固定版本的 AOSP [init](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/init/) 下的 first_stage_init.cpp、util.cpp、property_service.cpp 以及 [libfstab](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/fs_mgr/libfstab/) 下的 boot_config.cpp、fstab.cpp。保留原始许可，源码摘要由脚本校验，生成文件不发布。容器无挂载和透传，禁用网络，使用固定版本的 GCC、Clang、QEMU 和 fdtput。

~~~bash
set -euo pipefail
export SOURCE_DATE_EPOCH=1797986544 TZ=UTC
(cd stage26 && python3 -Bu stage.py | tee stage.log)
mkdir vm-stage
for mode in ok cmd dt duplicate charge; do
    python3 -Bu menu.py "$mode" 2>&1 | tee "vm-stage/$mode.log"
done
cmp vm-stage/ok/dual/result/{default,again}.png
~~~

见[验证记录](../../../docs/validation.md)。原始日志、截图和参考输入留在本机。
