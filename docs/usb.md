# USB-C 双角色与速率排查

[Xiaomi Pad 7 Pro 官方规格](https://www.mi.com/global/product/xiaomi-pad-7-pro/specs/) 给出的上限为 USB 3.2 Gen 1、5 Gbps。原厂板级设备树将控制器限制在 `super-speed`。本项目沿用这一上限。

## 为什么键盘插上没有反应

早期配置只有 `CONFIG_USB_DWC3_GADGET=y`。即使 Type-C 数据角色已显示 host，控制器也无法注册 xHCI 根集线器。板级 DTS 同时限定了 `peripheral` 和 `high-speed`，只连接 USB 2 PHY。调整桌面输入法无法让内核枚举到 USB 键盘。

[内核配置](../configs/kernel-muyu-omarchy.config) 打开 DWC3 dual-role 和 UAS。[板级补丁](../patches/linux/02-muyu-usb3-otg.patch) 连接 PMIC GLINK 的 HS 端点和 DWC3，接入 QMP 的 SS 端点及中断，保留方向检测、供电和 DP 路径。脱离主机模式后，设备端仍可提供串口和 USB 网络。

## 只读检查

以下命令在平板的 Linux 终端执行。拔插前后各运行一次，只查看 USB 状态，不读取按键内容。

```bash
zgrep -E 'CONFIG_USB_(DWC3_DUAL_ROLE|XHCI_PLATFORM|HID|ROLE_SWITCH)=' /proc/config.gz
for f in /sys/class/typec/port0/{data_role,power_role,orientation} /sys/class/usb_role/*/role; do
    if [ -r "$f" ]; then printf '%s  ' "$f"; cat "$f"; fi
done
for d in /sys/bus/usb/devices/[0-9]*-*; do
    [ -r "$d/speed" ] || continue
    printf '%s  %s Mbit/s  ' "${d##*/}" "$(cat "$d/speed")"
    cat "$d/product" 2>/dev/null || echo '无产品名称'
done
grep '^N: Name=' /proc/bus/input/devices
```

| 场景 | 应观察到的现象 |
| --- | --- |
| 直连键盘 | DWC3 切到 host，USB 列出键盘，输入设备列表出现键盘名称。用空白文本框验证输入 |
| 已有主机模式但没有外设 | 检查转接头的数据能力、供电和线材，换方向重测。仅有根集线器不能证明外设已连接 |
| USB 3 SSD 或 U 盘 | 直接连接支持 5 Gbps 的设备和线材。在实际外设对应的条目中找 `5000`。如果只有 `480`，当前走的是 USB 2 High-Speed |
| 接电脑 | DWC3 返回 device。检查下方 UDC、串口和网络，再在电脑侧验证实际连接 |

```bash
cat /sys/class/udc/*/{state,maximum_speed,current_speed}
ls -l /dev/ttyGS0
ip -brief address show usb0
```

UDC 在主机模式下可能不存在。`maximum_speed` 是能力上限，`current_speed` 才表示当前协商。未连接时可显示 `UNKNOWN`。链路速率和文件读写吞吐量应分别记录。

本机 #11 经 Hub 转接时协商为 480 Mbps。向同一台电脑传输数据的 SSH 样本中，USB NCM 为 6.20–22.33 MB/s，Wi-Fi 为 36.02–51.53 MB/s。结果只适用于这次转接环境，5 Gbps 仍需用支持 USB 3 的设备和线材直连验证。

普通启动时 initramfs 配置 ACM/NCM 和 DHCP。若一开机就处于 host 且没有 usb0，init 会在内存中创建本次启动的 udev 规则和 systemd-networkd 配置，等设备模式出现再绑定。此路径需要 systemd-networkd，尚待带键盘冷启动验证。

[返回项目主页](../README.md) · [真机验证记录](validation.md)
