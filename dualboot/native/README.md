# MUYU / 48 常驻开机菜单

小米平板 7 Pro 国行 8 GiB 测试机已完成 **B 槽 Omarchy → 原厂 A 槽 HyperOS → B 槽菜单**。此前的 [RAM / 04](../uefi/) 仍是独立的临时版本。这里公开菜单源码、启动检查和内存模拟器。设备配置、启动分区写入、GPT 与 UFS 硬件操作、恢复工具和二进制文件没有发布。

## 先跑离线测试

从仓库根目录运行，只需要 Bash、带 AddressSanitizer 和 UndefinedBehaviorSanitizer 的 C11 编译器、C++20 编译器及 Python 3.9 以上。无需管理员权限、镜像、Docker 或平板。

~~~bash
bash dualboot/native/test.sh
~~~

[模拟器](simulate.c) 用内存里的两组虚构数据调用[切换逻辑](transaction.h)。分别从 A 和 B 出发，测试备份失败、部分写入、未预期的页变化、回读错误、应答丢失及恢复失败。测试会检查每次修改后是否仍有完整的前一份或目标副本，并对无法判断的状态停止后续操作。它无法模拟真实掉电或存储设备缓存。

[策略测试](resident/test-policy.c) 分别在新进程核对原 #11 和 #M48，要求一次事务中看到的镜像版本保持一致。测试还覆盖启动字段、菜单报错排版、新旧会话、内核识别、按键提醒和系统数据校验。更多结果见[验证记录](../../docs/validation.md)。

## 从一次按键到下一次开机

1. [界面](resident/MuyuMenu.c)按 [TOML](resident/ram48.toml) 核对菜单。第二张卡片 HyperOS 对应配置第 5 项。默认倒计时 15 秒，音量键暂停。只有手选并再次确认才会请求 A。错误时保留两行状态和末尾错误码。
2. [UniXNU 改动](resident/main48.patch)作用于原 RAM / 04 已集成菜单后的 `Main.c`。手选时给同一个 [EFI 应用](resident/app48.c) 传入 `muyu.nativeA48`。空参数走 Omarchy，未知参数返回错误。应用校验和解压单份 Linux，在预留区写入请求和按位取反的副本。
3. [Linux 入口](resident/kernel48.py) 检查标记并清零，默认运行 `/init`，手选时运行 `/muyu-a`。[初始内存盘](resident/initramfs48.py) 在本次启动的 tmpfs 中暂存请求和 systemd 单元。默认启动不会创建选槽单元。
4. [请求检查](resident/request.h)和 [Linux 检查](resident/omarchy-guards.inc)核对本次内核、请求文件、供电和挂载。测试机的本地程序另外检查 13 份镜像、两组主备 GPT 和 UFS 启动目标，备份后才准备 A。成功回读后由 systemd 正常重启，交给原厂引导。
5. 原厂 A 已有 KernelSU Next。[启动完成回调模板](resident/boot-completed.sh.in)调用独立的回程程序，检查[系统和更新状态](resident/android-guards.inc)及两槽数据。成功后将**下次启动**准备为 B，Android 继续运行。模板中的程序摘要未绑定，不能直接安装。

[镜像检查](resident/resident.h) 仅接受本次已验证的组合。两端都需电量至少 30%、温度 5–43 °C 且电池健康。测试机切换时改变两组主备表共 10 页和 UFS 启动选择，保持两槽成功位及重试值。跨介质变化无法保证原子性。回读不明确时必须先核对硬件状态，不能重复提交或写回历史表。

## 如何阅读构建源码

- [界面素材生成](resident/art48.py)依赖 Pillow 与 Noto CJK 字体。菜单通过 [RAM / 04 的集成脚本](../uefi/integrate.py) 所用的项目结构接入。主界面已有长错误排版改动，无需再应用 [RAM / 04 的显示补丁](../uefi/fit-errors.patch)。
- Linux 改动以经过校验的 [#M36](../diagnostic/board/) 源码副本为起点。这里将 #M47 的中间改动和 #M48 的构建号修改合并展示。初始内存盘使用[四组隔离测试](resident/test-init48.sh)检查创建条件。路径、偏移、内核版本和摘要都与特定构建绑定。
- [压缩](resident/compress48.py)、[封装](resident/assemble48.py)、[内存盘布局](resident/disk48.py)和[模拟场景](resident/model48.py)沿用上一阶段的隔离构建目录。它们需要对应的工具链、生成源码、固件与原始输入，无法从公开仓库直接生成可启动镜像。`.inc` 为检查逻辑摘录，依赖本地适配层。模拟版只使用合成数据，未包含设备的真实表或分区地址表。
- 已安装设备的[操作与恢复注意事项](../../docs/dualboot.md)包括回程未执行、电量不足、快照和 OTA 的影响。其他机型或版本不要套用测试机的内存布局与镜像摘要。
