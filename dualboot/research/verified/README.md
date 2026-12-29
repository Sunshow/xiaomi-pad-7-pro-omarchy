# 从标准 Android Verified Boot 到小米启动服务

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

仅用于本机研究的隔离实验。目标是分开核对签名来源、原厂 init 实际挂载的系统、服务启动和磁盘请求。实机 [RAM / 43](../../diagnostic/origin/) 只运行自制检查程序，尚未从菜单执行原厂 init。

**最新结论**　原厂启动程序进入 late-fs，启动 vendor.boot-qti，vold 找到 IBootControl 的声明。厂商进程读取模拟 misc 时被 SELinux 拒绝，初始化失败，不能报告当前槽和下次目标。实机的 UFS 路径有自己的规则。从这些记录无法认定平板存在同一故障。


- [proof.py](proof.py) 检查第一阶段的顺序、A 的 10 个映射、8 个根摘要、挂载与切根。两种校验器合计 4 次完整返回、20 次拒绝，另有 3 组系统页错误对照。
- [sequence.py](sequence.py) 看见服务名所在的 rc 文件只认作配置被解析。启动还要有分配 PID 的记录。厂商自检、图形脚本和 QCV 检查退出码。9 次逐步补充资料的启动记录及 19 组不一致输入均已核对。
- [requests.py](requests.py) 逐条匹配虚拟控制器指令和读取事件，按虚拟 GPT 归属分类。早期 traced 样本有 1,157 对，40,939,520 B。该样本没有走到 Boot Control 启动。只读记录不能保证未来没有写入。
- 早期几组实验的 dm-verity 错误对应虚拟稀疏文件未收录的页。真实 A 系统的 8 个数据卷和树已在[另一次只读检查](../firststage/)中整体验证。缺页必须补充正确来源，保留 dm-verity 的拒绝行为。


[build.sh](build.sh) 只编译 [Android 15 r1 libavb](https://android.googlesource.com/platform/external/avb/+/refs/tags/android-15.0.0_r1/libavb/) 和本地 [verify.c](verify.c)。按 libavb.sha256 锁定 37 个上游文件，来源与校验见[验证记录](../../../docs/validation.md)。上游文件保留其许可。没有改动库。常规版本与仅在适配器开启 ASan、UBSan 的版本通过同一组对照。对整库开启 UBSan 的另一次构建运行中止，未计入通过。

校验器仅接收带固定合成 GPT 的普通文件，只通过管道传递成功结果。使用本版原厂公钥指纹和四个虚拟最低版本，不读写设备回滚计数。A 当前 init_boot 的 KernelSU 副本不被原厂描述接受。原厂通用盘与本机 init_boot_b 备份相同，实验使用未改动的原厂输入。没有修改 A 或 B，也不能把虚拟设备的公钥来源、回滚状态、引导参数用于真机。

[guest.py](guest.py) 运行 ARM64 QEMU virt、TCG、EL2 和没有网络的临时 NVMe 快照。内核和通用内存盘分别与已验的 boot 和 init_boot 有效载荷比较。使用原厂第一阶段 fstab、虚拟 PCI 路径、空白 metadata。没有 Android 用户分区、实际电源管理、真实 UFS 或完整的板级第一阶段驱动。所有原始材料、本机标识、工具、厂商镜像和日志仅保存在本地。


[compare.py](compare.py) 在隔离容器内把标准库原始结果交给[同一个 M43 文本检查器](../../diagnostic/origin/origin.h)，核对独立 avbtool 生成的对照指纹。只输出判断。ARM64 普通及 ASan、UBSan 构建各通过 1 次匹配及 10 组拒绝。输入来自虚拟机的验证链，硬件路径和设备数是测试条件。

[order.py](order.py) 对照本版系统及厂商启动规则。[storage_check.py](storage_check.py) 检查服务、时间顺序、挂载与命令结果。[gaps.py](gaps.py) 核对缺页位置。控制器可能预读未填充的邻页，判断中止须匹配内核实际报告的块号。[windows.py](windows.py) 统计读取的已知文件区间，不能由此推断函数被调用。[snapshot.py](snapshot.py) 区分配对读取、刷新和虚拟 metadata 写入，遇到未知命令、越界写入或不完整记录拒绝判断。

| 独立实验 | 观察到的结果 |
|---|---|
| traced | 音频进程启动时读到 vendor 第 6450 页。缺少树页 331084，完整性保护重启客机 |
| vendor | 加入完整 vendor 数据和树后启动日志、内存管理和三种服务管理进程。缺少 system_ext 树页 140066 |
| further | 补齐 system_ext 后启动 vold。对全零虚拟 metadata 的初始化尝试被 SELinux 拒绝，1,728 次控制器命令都是读取。在物理分区等待期间达到 150 秒观察时限 |
| clean | 使用新建空 F2FS。第一阶段成功挂载 metadata，第二阶段按真实顺序等待六个不存在的物理分区，约 120 秒后到达 post-fs。vdc checkpoint markBootAttempt 退出 0，随后缺少 product 树页 1202038。1,756 次命令均为读取 |
| runtime | 补齐 product 启动范围后，msm_sysstats 缺少 qcom_is_dma_buf_file。vendor.modprobe 退出 1。停在等待驱动就绪的动作，未启动选槽服务 |
| heaps | [补入厂商模块](ramdisk.py)及硬依赖，共 10 个。msm_sysstats 正常加载，厂商脚本退出 0，等待属性已满足。首次进入 late-fs，启动 vendor.boot-qti。vold 未找到接口声明。服务读不到 misc，初始化失败 |
| factory | 使用未经改动的完整厂商归档与通用盘。虚拟板没有 Gunyah，gunyah_qcom 加载返回 No such device，原厂 init 退出，内核 panic。控制器只有 11 次读虚拟 GPT |
| cliffs | 在 heaps 上加入虚拟机型。vold 在 VINTF 中找到 IBootControl/default，但未取得服务。读取 misc 仍报路径不存在 |
| bus | [模拟平台总线和第 17 个分区](virtual_bus.py)。原厂服务能找到路径。SELinux 拒绝对 nvme0n1p17 的 getattr，随后 bootcontrol_init 失败。观察期内没有对模拟 misc 的读写 |

启动检查点、确认 A/B 启动成功、切活动槽是三种不同操作。markBootAttempt 退出 0 不能证明后两者会被调用或不会写表。多个驱动和模拟硬件功能缺失，不能由进程启动推断服务可用。

### 选槽服务的证据边界

[control.py](control.py) 按启动进程、退出码、加载记录、服务调用方 PID 和错误文本逐项核对。原厂 QCV 脚本依据 soc_id 把 614、642 映射到 SM8635 和 cliffs。虚拟机没有这个节点。给模拟平台指定 cliffs 后，[VINTF 选择规则](https://android.googlesource.com/platform/system/libvintf/+/refs/tags/android-15.0.0_r1/VintfObject.cpp#357) 能读到本版清单。没有写入模块就绪属性，没有以服务声明代替调用结果。

runtime、heaps、cliffs、bus 分别有 2,544、3,196、3,096、3,073 次读。每次运行另有四次写、一次刷新和一次含两段的丢弃。写入和丢弃均落在新建的虚拟 metadata。各次 NVMe 快照互相独立。模拟 misc 除 Virtual A/B v2 的空闲状态头外全为零。未复制真机 misc 或用户内容。

[labels.py](labels.py) 使用 Ubuntu libselinux 3.5 的文件匹配接口，只比较路径字符串。虚拟机四个设备都匹配通用 block_device，符合实际拒绝记录。按本机读回的 UFS 名称，misc、metadata 分别匹配 misc_block_device、metadata_block_device，boot_a 和 boot_b 均匹配 boot_block_device。未验证真机运行时属性或任何写入权限。

[transport.py](transport.py) 让原厂 GKI 在同一虚拟板上轮流观察两种控制器。使用只读 sysfs 和空白磁盘，[观察程序](transport.c) 不打开块设备。0 到 10 秒内每秒采样一次。QEMU 8.2.2 的 PCI UFS 可枚举，始终未绑定，NVMe 始终有驱动和磁盘。不能把 PCI UFS 当作高通平台 UFS 的已验证替代品。完整命令、失败记录与摘要见[验证记录](../../../docs/validation.md)。


仅在已核实为无网络、无宿主挂载、无设备透传、非特权的专用容器中重建。原始脚本依赖该容器的 ARM64 编译器和 QEMU 版本。每次用全新目录，实验只接受原有的 /tmp/m15-placement.随机串/bundle-m43.随机串/verified 结构。输出文件已存在时停止。

| 相对路径或文件 | 用途 |
|---|---|
| libavb、libavb.sha256、verify.c、build.sh | 原厂库与虚拟磁盘适配，构建产物在 build-local |
| volumes.py、samples.py、content.py、coverage.json、../probe/lp.bin、full.bin、extra.bin | [第一阶段](../firststage/)的布局、样本、固定 LP 和签名覆盖范围 |
| verified 下七份原厂镜像、init_boot_b.img、init_boot_a_kernelsu_current.img | 校验及拒绝对照。补丁版只参与拒绝测试 |
| gki.raw、a-virt、signed-system.bin | 原厂 GKI、[第一阶段实验输入](../firststage/prepare.py)、system 数据与树，另附独立尾部与描述 |
| ../probe/origin.h、../probe/match.inc、compare.cc | M43 源码和 [avbtool 参考](../firststage/reference.py)生成的私有比较数据 |
| vendor.signed、system_ext.signed | 同版本只读数据和树，按 [complete.py](complete.py) 校验并装入虚拟盘 |
| ../probe/layout.h、first-stage.fstab、[diskless.py](../gki/diskless.py) 和当前目录的 [early_modules.py](../mapping/early_modules.py) | 本机匿名分区标签、原厂规则、构建虚拟归档与解析工具。不能用真机 GPT 或 Android 用户数据代替 |
| blank.f2fs、post_pages.bin | 本机创建的空白临时文件系统和额外的 product 启动页，含上级校验分支 |
| index.py、dump.erofs、catalog.bin 和 [policy.py](policy.py) 中指定的各批 .bin | 先验证目录和叶页，逐批放入稀疏磁盘。系统卷签名清单固定，客户机无权指定平板读取地址 |

在已按摘要核对这些私有输入的新实验目录，依次运行以下命令。检验接收的消息和停止位置时用上面的独立检查器。serial 是串口记录，trace 是虚拟磁盘事件。模拟器超时、触发重启或分配进程都不能当作桌面启动成功。

~~~bash
set -eu
bash build.sh
cp -n build-local/verify build-local/verify-san build-local/verify-bus .
python3 -IBu regression.py > tests.log
python3 -IBu compare.py
python3 -IBu guest.py
python3 -IBu start.py
python3 -IBu second.py
for stage in policy compiled bootstrap qcom loader services traced vendor
do
    python3 -IBu policy.py "$stage"
done
~~~

首次稀疏验证使用 guest.py 生成的 boot.log，归档时名为 sparse.log。further 预期超时，串口和控制器记录仍会保留。运行 clean 和 runtime 前，使用本机留档且已校验的 blank.f2fs，绝不能用真实 metadata。该空文件系统由 Ubuntu f2fs-tools 1.16.0-1 在 64 MiB 普通临时文件内创建，不同的空文件系统可能有不同摘要。见[验证记录](../../../docs/validation.md)。

~~~bash
python3 -IBu policy.py further
python3 -IBu policy.py clean
python3 -IBu policy.py runtime
python3 -IBu policy.py heaps
python3 -IBu policy.py factory
python3 -IBu policy.py cliffs
python3 -IBu policy.py bus
python3 -IBu transport.py UFS
python3 -IBu transport.py NVMe
python3 -IBu labels.py
~~~

上面每行独立运行。runtime、heaps 在 330 秒结束观察，cliffs、bus 在 390 秒结束，超时会返回非零并保留串口和控制器记录。factory 的内核 panic 会使 QEMU 正常退出。两种情况都要核对记录。普通与 bus 校验器分别固定两种合成表头，原厂校验库及密钥、版本检查不变。仅用于虚拟机的参数和工具不进入菜单构建。
