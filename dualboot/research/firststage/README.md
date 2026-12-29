# 小米原厂第一阶段与签名数据核对

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

这里分开回答三个问题。当前结果没有在平板上从菜单启动 HyperOS。

| 问题 | 已核实的范围 |
|---|---|
| 原厂 init 用哪一组分区 | 在断网、无设备透传的虚拟机中，A 和 B 分别请求同槽的 7 个物理启动分区及 metadata、super。各创建 8 个同槽系统映射及两个 COW 映射。两份自身 LP 都缺失时拒绝，未借用另一组 |
| 现有的 A 系统内容是否完整 | 在生产 Omarchy 中只读核对 8 个卷。2,366,427 个 4 KiB 页全部与本版签名描述中的树根相符，包括数据和校验树。未验证 FEC 冗余、可写数据或厂商回滚状态 |
| 启动程序是否收到正确的引导信息 | 原厂 init 在合成总线匹配后能解析 LP。提供 7 份原厂启动副本时，合成配置缺少引导器提供的校验信息，在 vbmeta.size 检查处停止。真机要独立测量。见 [RAM / 43](../../diagnostic/origin/) |


无需平板。私有对照文件、签名输入、设备分区信息和原始串口日志仅在本机。检查程序明确要求模拟启动在指定阶段停止。

[prepare.py](prepare.py) 从已有的虚拟机内存盘和第一阶段挂载表重建两个固定输入。使用通用原厂 init，保留 fstab，通用虚拟机没有原厂 SoC 外设，未加入厂商模块归档。原厂版本来自未打补丁的备份，已核对其通用归档与本机 init_boot_b 备份相同。没有用当前 A 的 KernelSU 补丁入口代替原厂版本。

[volumes.py](volumes.py) 创建私有稀疏文件、虚拟 GPT 和 4 KiB NVMe 设备。空白 metadata，无用户分区。super 按本机容量建立，仅使用 401,408 B 的 LP 记录。chain 另填入 7 份受摘要约束的启动副本。所有模拟设备均使用临时快照。[route.py](route.py) 在 QEMU virt EL2 使用原厂内核，对照复数 boot_devices 与单数 bootdevice。虚拟控制器和真实 UFS 路径不同。仅改动单数字段不能让 Android 创建对应的全局 by-name 链接。参考 [AOSP devices.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/init/devices.cpp)。

原始控制台 1 至 4 有日志节流，未用于计算完整映射。重建时在无设备、无挂载、无网络的本机隔离容器内使用新建的 bundle-m42.随机串/factory，按[验证记录](../../../docs/validation.md)准备同一版实验输入和核验工具，verified 目录放 7 个原厂文件，另需私有 super.json、LP 参考、内核和 diskless.py。新目录里运行以下命令。单测只分析已有日志，不会连接真机。

~~~bash
set -eu
python3 -IB prepare.py
for item in '5 a both' '6 b both' '7 a b-only' '8 b a-only' '9 a a-only' '10 b b-only' '11 a labels' '12 a both muyu' '13 a both single' '14 a both both' '15 a stock-a' '16 a chain'
do
    set -- $item
    number=$1
    shift
    python3 -IBu route.py "case$number" "$@"
done
~~~

未传总线参数时使用 qemu 默认值。无盘日志另见本机 2357、2360 记录。每个场景的串口输出保存为 case编号/serial，导出到 tests/case编号.log 再用 [evidence.py](evidence.py) 独立复核。模拟盘没有系统文件，不能作为 Android 启动方案。


[audit.py](audit.py) 固定 Android 15 r1 的 [AOSP avbtool](https://android.googlesource.com/platform/external/avb/+/android-15.0.0_r1/avbtool.py) 和 OpenSSL，核对 4 份本地原厂签名、3 组子公钥与 5 份文件的签名覆盖部分。未从芯片独立认证根公钥。[reference.py](reference.py) 只生成两个对照指纹，供检查程序比较真实传入信息。没有生成或覆盖 AVB 启动输入。参考 [fs_avb.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/fs_mgr/libfs_avb/fs_avb.cpp)。

[coverage.py](coverage.py) 先验证签名，再逐项核对 EROFS 长度、数据块大小、树和冗余区范围，拒绝其他版本或重叠。A 的两个 COW 都不覆盖 A 的 8 个卷。B 的 odm_b-cow 与 A 的三个卷范围相交 104,030,208 B，未观察到真实写入。不能把 B 的 COW 当作空闲空间。

[content.py](content.py) 仅允许本次固定范围和设备身份。每次按 1 MiB 读取，在平板内逐级检验所有页。只输出卷名、计数和耗时。现场命令另有 USB、同一会话、内核、快照及 UFS B 的约束，不提供任意路径读盘接口。[samples.py](samples.py) 另取固定系统样本及其上级校验页，供无盘虚拟机核对。两者都没有挂载设备、读个人文件或写回分区。详见[验证记录](../../../docs/validation.md)。
