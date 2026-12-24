# 在通用 EFI 同时放入两份压缩内核，只启动 Linux

使用 [#M21](../../diagnostic/inplace/) 的离线测试目录副本，需要该实验生成的报告、合成数据和改过的虚拟设备树。加入本目录两个 Python 文件及 [probe.c](../probe.c)。`gki.raw` 是本机自有的 boot_a v4 备份中 35,817,984 B 的原厂内核。只读取普通文件，禁止透传块设备。工具和输入摘要由脚本锁定。使用原构建环境的 TianoCompress 和 Clang、LLD。

```bash
python3 -B prepare.py
for mode in el1 el2 a710; do
  python3 -B paired.py "$mode" "pair-$mode"
done
```

prepare.py 验证解压后与输入逐字节一致。保留板级树的 Linux 只测压缩大小。paired.py 在临时目录生成仅接受 Ubuntu 通用 EFI 的测试程序，移除原探针中加载 GKI 的路径。数据盘有两个压缩文件，EFI 仅打开 Linux。菜单放在另一只读盘，数据盘的剩余字节不能直接当作实机余量。

三组均完成菜单、解压、CRC32、退出 EFI、原生入口和 /init 验证。GKI 没有执行，未产生可供平板使用的双内核镜像。详见[验证记录](../../../docs/validation.md)。
