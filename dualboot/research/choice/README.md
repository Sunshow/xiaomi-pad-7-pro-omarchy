# 中文双选菜单的虚拟机测试

该目录只在 QEMU virt 的 Ubuntu EDK II 中使用。菜单选中 Android 后还需第二次确认，音量键可取消。GKI 是本机已有的 6.1.75 内核，设备树、两个归档和启动配置为合成样本。PID 1 仅为测试程序。没有运行 HyperOS 或厂商启动服务。QEMU 两个 FAT 只读，无设备透传，禁止把实验程序装上平板。

在隔离 ARM64 容器的 /tmp 下新建 dual 工作目录。把 [RAM / 04](../../uefi/) 已集成的 /project 源码复制为 dual/project，不含已有 Build 及自动生成的 Conf 缓存。准备本目录源码、原菜单 art.py、unixnu.toml、env.sh、[虚拟面板源码](../../diagnostic/phases/virtual_panel.c)、[GKI 实验](../gki/)的输入及 [#M23](../../diagnostic/packed/) 的 Image、loader-el2.efi、verify_handoff.py 和 marker.py。所有输入摘要见 prepare.py。使用本地已有的 Mu Basecore、Clang、LLD、QEMU 和字体。下列命令从 dual 执行。

~~~bash
set -euo pipefail
python3 -IB overlay.py
sed "s|/project|$PWD/project|g" env.sh > lab-env.sh
(
    source lab-env.sh
    test "$WORKSPACE" != /project
    export SOURCE_DATE_EPOCH=1797984000
    build -n 6 -p Platforms/Xiaomi/muyuPkg/muyu.dsc -m UniXNUPkg/Application/UniXNU/UniXNU.inf \
      -a AARCH64 -b RELEASE -t CLANGPDB -D BUILDID_STRING=muyu -D MEMORY_PROTECTION=TRUE \
      -D SHIP_MODE=FALSE -D FD_BASE=0xB0100000 -D FD_SIZE=0x300000 -D FD_BLOCKS=0x300
    cp Build/muyuPkg/RELEASE_CLANGPDB/AARCH64/UniXNU.efi ../
)
export SOURCE_DATE_EPOCH=1797986544 TZ=UTC
python3 -B prepare.py
for case in default android cancel navigation corrupt missing mismatch; do
    python3 -B exercise.py "$case" "t1-$case"
done
for case in guest reset; do
    python3 -B return_test.py "$case" "$case"
done
~~~

主测试中，选择 Omarchy 和选择 Android 使用同一份 FAT。Android 侧的合成归档长度短于实测值，保持起点，余下填零。guest 由模拟 PID 1 请求重启，reset 在启动测试程序后由 QMP 复位。两次均返回同一菜单，再走默认项到 #M23 的 /init。另有[用户程序运行前的中断测试](../args/)。

对照槽位时，另放入 [check_slot_consumers.py](../check_slot_consumers.py) 和它固定的四个输入、Android 15 [boot_config.cpp](https://android.googlesource.com/platform/system/core/+/android-15.0.0_r1/fs_mgr/libfstab/boot_config.cpp) 以及 [init.c](../gki/init.c)。运行以下命令。

~~~bash
python3 -B slot_guest.py a reada
python3 -B slot_guest.py b readb
~~~

测试程序把参考代码中的读取函数和本机 19 条 fstab 规则编入临时 PID 1。GPT 位、属性来源是模拟值，只计算 8 个逻辑分区名称，不实际挂载。保留第三方代码的声明，生成文件只在临时目录。见[验证记录](../../../docs/validation.md)。
