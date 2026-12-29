# 休眠误唤醒、蓝牙挂起与闲置熄屏

本文针对运行主线 Linux 7.4-rc3 与 Omarchy 4.6.1 / 4.6.3 的小米平板 7 Pro（`muyu`，SM8635）。默认系统在进入 `deep` 休眠或静置满 5 分钟时会出现三类独立现象，可按需部署对应的 udev 规则、systemd 挂起服务与桌面补丁钩子。

## 现象与原因

1. **进入深睡数分钟后自动唤醒**。SM8635 设备树的 `qcom,pdc-ranges` 将 `c228000.thermal-sensor`、`c229000.thermal-sensor` 和 `c22a000.thermal-sensor` 的阈值中断映射到高通 PDC 唤醒控制器（引脚 26–28），且驱动默认开启 `power/wakeup = enabled`。平板进入 PSCI `deep` 休眠后机身自然降温，越过 TSENS `uplow` 阈值时由 PDC 直接从硬件层唤醒 SoC（内核 `pm_wakeup_irq` 可能保持为空）。此外，未启用无线唤醒（WoWLAN）时，PCIe 根端口 `0000:00:00.0`（`PEWAKE#` GPIO 81 接入 PDC）、`mhi0` 以及 `qcom-battmgr-bat` 电量上报也默认打开了 `wakeup`。
2. **第二次挂起触发 `irq 171: nobody cared` 并导致蓝牙失效**。WCN7850 蓝牙串口挂在 `888000.serial`（`qcom_geni_serial`）。系统挂起阶段若控制器仍处于绑定状态，可能触发未处理的电平中断风暴，内核随即禁用 `IRQ #171`，恢复后 `hci0` 无法响应。
3. **静置 5 分钟后从屏保退回亮屏桌面，且休眠前锁屏服务报错**。纯触屏场景下，Omarchy 的 `LockView.qml`（基于 `ext-session-lock-v1`）不包含内置屏幕键盘，同时会遮挡 `zwlr_layer_shell_v1` 顶层的 `wvkbd-mobintl`，因此无外接键盘时通常不启用 PAM 密码锁屏（`/etc/pam.d/omarchy-lock-password` 不存在）。此时默认闲置策略在 150 秒启动屏保、300 秒执行 `omarchy-system-lock`：`omarchy-shell lock lock` 返回 `missing-pam` 拒绝锁屏，紧接着脚本杀掉 `omarchy-screensaver`，屏幕回到常亮桌面；系统挂起前 `omarchy-sleep-lock.service` 也会因 `missing-pam` 退出失败。

## 屏蔽深睡误唤醒源

[唤醒规则](../configs/udev/rules.d/99-muyu-wakeup.rules)仅关闭 `*.thermal-sensor`、`0000:00:00.0`、`mhi0` 和 `qcom-battmgr-bat` 的 `power/wakeup`，保留电源键 `pwrkey`、RTC 定时唤醒 `rtc@6100` / `alarmtimer`、按键/霍尔 `gpio-keys` 以及 USB 供电插拔唤醒。

```bash
sudo install -D -m 0644 -o root -g root \
  configs/udev/rules.d/99-muyu-wakeup.rules \
  /etc/udev/rules.d/99-muyu-wakeup.rules
sudo udevadm control --reload
sudo udevadm trigger --action=add --subsystem-match=platform --subsystem-match=pci --subsystem-match=mhi --subsystem-match=power_supply
```

核对四个目标均已变为 `disabled`，且电源键仍为 `enabled`：

```bash
for p in \
  /sys/devices/platform/soc@0/c228000.thermal-sensor/power/wakeup \
  /sys/devices/platform/soc@0/c229000.thermal-sensor/power/wakeup \
  /sys/devices/platform/soc@0/c22a000.thermal-sensor/power/wakeup \
  /sys/devices/platform/soc@0/1c00000.pcie/pci0000:00/0000:00:00.0/power/wakeup \
  /sys/devices/platform/pmic-glink/pmic_glink.power-supply.0/power_supply/qcom-battmgr-bat/power/wakeup \
  /sys/devices/platform/soc@0/c400000.spmi/spmi-0/0-00/c400000.spmi:pmic@0:pon@1300/c400000.spmi:pmic@0:pon@1300:pwrkey/power/wakeup
do
  [ -e "$p" ] && printf '%s = %s\n' "$p" "$(cat "$p")"
done
```

## 蓝牙串口挂起保护

[挂起脚本](../scripts/muyu-bt-sleep)与[系统单元](../configs/systemd/system/muyu-bt-sleep.service)通过 `Before=sleep.target` 和 `StopWhenUnneeded=yes` 在进入休眠前记录蓝牙开关状态并解绑 `888000.serial`，唤醒后自动重绑驱动并按原状态恢复蓝牙电源。

```bash
sudo install -D -m 0755 -o root -g root scripts/muyu-bt-sleep /usr/local/sbin/muyu-bt-sleep
sudo install -D -m 0644 -o root -g root \
  configs/systemd/system/muyu-bt-sleep.service \
  /etc/systemd/system/muyu-bt-sleep.service
sudo systemctl daemon-reload
sudo systemctl enable muyu-bt-sleep.service
```

可在不进入休眠的情况下单独验证解绑与重绑链路：

```bash
sudo /usr/local/sbin/muyu-bt-sleep pre
test ! -e /sys/bus/platform/drivers/qcom_geni_serial/888000.serial
sudo /usr/local/sbin/muyu-bt-sleep post
sleep 2
test -e /sys/bus/platform/drivers/qcom_geni_serial/888000.serial
bluetoothctl list
```

## 无密码锁屏时的闲置 DPMS 熄屏

[结构化补丁脚本](../scripts/apply_patches.py)对 `omarchy-system-lock`、`omarchy-system-sleep-lock` 和 `idle/Service.qml` 做了条件适配：

- 仅当 `omarchy-shell lock lock` 返回 `missing-pam` 时，`omarchy-system-lock` 在结束屏保后调用 `omarchy-brightness-display off` 关闭显示输出（DPMS off），`idle/Service.qml` 记录待唤醒标记，下次触屏或按键触发 Wayland `IdleMonitor` 恢复时自动调用 `omarchy-system-wake` 点亮屏幕；
- `omarchy-system-sleep-lock` 在收到 `missing-pam` 时同步状态后正常返回 `0`，避免 `omarchy-sleep-lock.service` 标记失败；
- 若用户自行接入外接键盘并配置了 `/etc/pam.d/omarchy-lock-password`，`lock_reply` 不再是 `missing-pam`，脚本自动走上游原生密码锁屏逻辑。

安装与 Pacman 升级自动重打步骤见[桌面触屏与升级防覆盖](desktop.md#升级后自动重打桌面与闲置补丁)。卸载本页的硬件规则与挂起服务时，执行 `sudo systemctl disable muyu-bt-sleep.service`，删除 `/etc/systemd/system/muyu-bt-sleep.service`、`/usr/local/sbin/muyu-bt-sleep` 和 `/etc/udev/rules.d/99-muyu-wakeup.rules`，再重载 systemd 与 udev 并重启即可。

[返回项目主页](../README.md) · [桌面与触屏配置](desktop.md) · [验证范围](validation.md)
