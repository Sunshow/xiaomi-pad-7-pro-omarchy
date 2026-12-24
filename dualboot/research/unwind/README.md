# 子程序提前返回后继续选择 Omarchy

[第一阶段实验](../stage/)只覆盖加载前拒绝、成功启动及随后复位。旧实验若从 StartImage 返回会一直等待，避免固件继续引用已经释放的程序。本目录另建 QEMU 测试应用，在 EFI 启动服务仍有效时处理这条返回路径。平板、生产菜单和原实验的校验基线均未改变。

[unwind.inc](unwind.inc) 先保存原设备树指针，检查是否已有提供内存盘的协议，只在没有冲突时装入虚拟树并注册 LoadFile2。若失败或子程序返回，撤销本次安装的协议并恢复表项，核实子程序是否仍加载，必要时卸载。还要核对原始合成 B 配置、虚拟树、子程序句柄和协议。只有清理通过后才把错误返回菜单。子程序正常返回也表示系统没有接管，按中止处理。

| 样本 | 验证范围 |
|---|---|
| normal | 真实 GKI 只在 QEMU 执行。沿用合成输入和自制 /init，复位后再次显示菜单，默认选 Linux |
| loaded、tree、registered | 仅加载原厂 GKI，在加载后、换树后或注册内存盘后模拟失败。未进入 GKI |
| abort、returned | [模拟 EFI 子程序](returning.c) 实际获取 22,337,604 B 合成内存盘，分别返回 EFI_ABORTED 和 EFI_SUCCESS |
| present、busy | 额外提供一棵已有设备树，核对指针和内容都恢复。已有 LoadFile2 时拒绝启动子程序并保留原有接口 |
| retry | 同一虚拟机连续选择两次 abort，核对错误截图和清理次数。第二次返回后再等超过 15 秒，确认计时器没有重启，然后手选 Linux |

只适用于已经返回固件的情形。子程序不返回、退出启动服务后崩溃、固件清理接口自身失败都不能依赖这个机制。若不能脱离悬挂引用，本实验保留等待逻辑。没有验证平板上的硬件恢复，也没有启动 HyperOS。

## 隔离复建

先按[第一阶段说明](../stage/)完成成功组，在同一无网络、无设备透传的 dual 目录放入本目录五份源码。复用 vm-stage/ok/dual 的固定输入和工具，脚本先校验摘要。测试仅使用 QEMU virt 和 Ubuntu EDK II，FAT 均为只读。不要复制到平板。

~~~bash
set -euo pipefail
export SOURCE_DATE_EPOCH=1797986544 TZ=UTC
mkdir vm-unwind
for mode in normal loaded tree registered abort returned; do
    python3 -Bu recovery.py "$mode" 2>&1 | tee "vm-unwind/$mode.log"
done
python3 -Bu retry.py 2>&1 | tee vm-unwind/retry.log
for mode in present busy; do
    python3 -Bu occupied.py "$mode" 2>&1 | tee "vm-unwind/$mode.log"
done
~~~

每组最终都要通过 QMP 核对 Linux #M23 的启动横幅、notes 和 /init 记录。完整结果见[验证记录](../../../docs/validation.md)。
