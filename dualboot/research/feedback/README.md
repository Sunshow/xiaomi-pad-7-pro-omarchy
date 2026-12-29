# 原厂内核在同一次启动内报告结果的条件

> 离线研究记录。当前常驻方案见 [MUYU / 48](../../native/)。本目录依赖指定版本的外部输入。

[验证记录](../../../docs/validation.md) 未取得前一轮控制台。为了让用户少拍录像，先核对普通启动前是否具备 USB 串口所需的组件。本目录只做离线检查和无磁盘虚拟机实验。没有给真实平板安装或加载模块。


[usb_inputs.py](usb_inputs.py) 复用[固定的 107 备份及导出表检查](../mapping/early_modules.md)，根据四棵设备树中实际引用的节点和对应的模块别名确定范围。三处引用和一个节点状态各做一次单项异常。四棵树的 16 个异常均被拒绝。

| 角色 | 归档中的模块 |
|---|---|
| 高通 USB 控制器 | dwc3-msm |
| USB 2.0 PHY | phy-msm-snps-eusb2 |
| USB 3.x PHY | phy-msm-ssusb-qmp |
| eUSB2 中继器 | repeater-qti-pmic-eusb2 |
| extcon 引用 | eud |

这 5 个模块均不在普通首批 125 个模块中。包含硬依赖时共 39 个，其中 23 个也在普通清单中。加上存在于归档中的建议前置模块后共 41 个，全部可在 Recovery 清单找到。版本表的 2,209 条引用全部匹配。这里仅检查静态依赖，不能据此把 Recovery 清单整体加载到正常系统。时钟、供电、引脚、PHY 和 Type-C 角色切换仍可能依赖其他设备。

dwc3_msm 的 softdep 中还列出 phy-msm-snps-hs，归档中未找到。四棵参考树中的 USB 2.0 节点均匹配 phy-msm-snps-eusb2，Recovery 清单第 214 项是此模块，下一项是 dwc3-msm。[Android 15 r1 的 InsmodWithDeps](https://android.googlesource.com/platform/system/core/+/refs/tags/android-15.0.0_r1/libmodprobe/libmodprobe.cpp#354)会检查硬依赖的加载结果。对建议前置项，它传入 false 并忽略返回值。没有证明小米使用完全相同的实现或初始化一定成功。


[virtual33.py](virtual33.py) 在单独的 feedback 目录使用 #M32 固定的 guest32.cc、diskless.py、vendor32.py、vendor.data 和 gki.raw。运行 python3 -IBu virtual33.py。完整准备命令见[验证记录](../../../docs/validation.md)。本地使用的备份和第三方内核不随源码分发。

[probe.cc](probe.cc) 检查虚拟机型号和 PID 1、确认没有 UDC 或 SCSI 主机。只有模拟的早期选槽和后期选槽一致选 A、下次目标为 B、来源只有一个时才测试创建和删除 USB ACM 函数。控制器没有绑定。普通 B、两种方向的来源冲突、后缀相同但有两个来源的样本都跳过。通过 QEMU 虚拟串口采集测试日志。没有向 Mac 通过 USB 发送数据，没有加载厂商驱动、执行 Android 服务或访问磁盘。

后续要先核清硬件依赖和可观测的回退行为，再评估原厂内核实机试验。本测试不能证明真实 USB 枚举或串口能用，也不能证明 Android 会保持 B 活动。
