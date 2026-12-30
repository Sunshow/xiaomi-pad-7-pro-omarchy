# 休眠误唤醒、插电待机与电池守护

本文针对运行主线 Linux 7.4-rc3 与 Omarchy 4.6.1 / 4.6.3 的小米平板 7 Pro（`muyu`，SM8635）。默认系统在进入 `deep` 休眠、插电挂起或静置熄屏时会出现多类高通平台与 Wayland 会话交互问题，可部署下述 udev 规则、挂起协调脚本、空闲守护服务及桌面补丁钩子协同解决。

## 现象与原因

1. **拔线进入深睡数分钟后自动唤醒**。SM8635 设备树的 `qcom,pdc-ranges` 将 `c228000.thermal-sensor`、`c229000.thermal-sensor` 和 `c22a000.thermal-sensor` 的阈值中断映射到高通 PDC 唤醒控制器（引脚 26–28），且驱动默认开启 `power/wakeup = enabled`。平板进入 PSCI `deep` 休眠后机身降温越过 TSENS `uplow` 阈值时由 PDC 直接唤醒 SoC。此外，PCIe 根端口 `0000:00:00.0`、`mhi0` 与 `qcom-battmgr-bat` 也默认开启了 `wakeup`；而 ADSP 的 `qcom-ipcc` / `qcom_glink_smem` 在内核驱动中硬编码了 `IRQF_NO_SUSPEND`，仍可能产生无物理按键的后台唤醒。
2. **插电点休眠陷入每 6 秒一次的唤醒风暴与“假死”**。外部 USB 或无线供电在线（`qcom-battmgr-usb/online=1`）时，ADSP `PMIC_GLINK` 每 4～8 秒会通过 `IRQF_NO_SUSPEND` 的 `glink-smem` 上报充电电流/电压遥测，每次唤醒都会触发 `1d84000.ufshc` 约 2 秒的 `ufshcd_uic_hibern8_exit` 链路恢复重置与用户态 cgroup 冻结，一小时内累计重置四百余次并吞掉短按电源键。
3. **第二次挂起触发 `irq 171: nobody cared` 并导致蓝牙失效**。WCN7850 蓝牙串口挂在 `888000.serial`（`qcom_geni_serial`）。内核进入 `deep` 挂起时若控制器仍保持绑定，可能引发电平中断风暴并导致内核禁用 `IRQ #171`。
4. **纯触屏无密码锁屏时闲置亮屏与整夜耗电**。纯触屏场景下，Omarchy 的 `LockView.qml`（`ext-session-lock-v1`）无内置虚拟键盘且会遮挡 `wvkbd-mobintl`，未启用 `/etc/pam.d/omarchy-lock-password` 时 `omarchy-system-lock` 会收到 `missing-pam` 并杀掉屏保退回亮屏桌面；此外若屏幕由命令而非物理输入点亮，Wayland `ext-idle-notify-v1` 可能停留在 `idle=true, inIdleCycle=false` 而不再触发下一次熄屏，且默认配置无熄屏后自动深睡计时器。
5. **唤醒瞬间 `omarchy-sleep-lock.service` 报错重启**。该用户服务默认 `RestartSec=2`，在 `systemd-logind` 的 `PreparingForSleep` 尚未复位为 `false` 前抢先调用 `systemd-inhibit --what=sleep`，触发 `The operation inhibition has been requested for is already running`。

## 1. 屏蔽可配置的误唤醒源

[唤醒规则](../configs/udev/rules.d/99-muyu-wakeup.rules)仅关闭 `*.thermal-sensor`、`0000:00:00.0`、`mhi0` 和 `qcom-battmgr-bat` 的 `power/wakeup`，保留电源键 `pwrkey`、RTC `rtc@6100` / `alarmtimer`、按键/霍尔 `gpio-keys` 以及 USB 供电插拔唤醒。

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

## 2. 插电/电池分流休眠协调与蓝牙保护

[挂起协调脚本](../scripts/muyu-bt-sleep)、[系统单元](../configs/systemd/system/muyu-bt-sleep.service)、[`systemd-suspend` 覆盖项](../configs/systemd/system/systemd-suspend.service.d/20-muyu-suspend.conf)及[用户睡眠锁等待配置](../configs/systemd/user/omarchy-sleep-lock.service.d/10-muyu-wait-logind.conf)共同处理挂起链路：

- **外部供电在线（Charging Standby）**：点击休眠时关闭面板 DPMS（双路 KTZ8866 背光 `bl_power=4`，触控 IC 挂起），将性能档切至 `power-saver`、Adreno 735 限频 `500 MHz`，并在 `suspend-exec` 阶段跳过内核 `deep` 挂起，彻底规避 ADSP 充电遥测唤醒与 UFS 重置风暴；单击电源键约 0.3 秒即可点亮桌面。
- **纯电池供电（Deep Suspend + Dark Resume）**：挂起前关闭 DPMS 并解绑 `888000.serial`；唤醒后比对电源键、音量键、霍尔传感器、RTC 及 USB 插拔状态。若属于 ADSP 后台无输入唤醒（Dark Resume），保持面板黑屏自动重新挂起，且跨暗唤醒周期保留初始按键中断计数（消除重挂起窗口的按键盲区）。
- **快醒熔断与低电保护**：若连续 3 次在 45 秒内发生后台唤醒，触发熔断并停留在 DPMS 黑屏节能待机（冷却 15 分钟），不再死循环刷写 UFS；纯电池放电至 `<=3%` 时直接干净执行 `systemctl poweroff`，避免 `0%` 硬件欠压掉电导致 PMIC RTC 归零。
- **无 PAM 会话噪音**：跨用户会话调用统一通过 `setpriv` 降权，不在 `PreparingForSleep` 期间向 `systemd-logind` 发起 PAM 会话创建。

```bash
sudo install -D -m 0755 -o root -g root \
  scripts/muyu-bt-sleep \
  /usr/local/sbin/muyu-bt-sleep
sudo install -D -m 0644 -o root -g root \
  configs/systemd/system/muyu-bt-sleep.service \
  /etc/systemd/system/muyu-bt-sleep.service
sudo install -D -m 0644 -o root -g root \
  configs/systemd/system/systemd-suspend.service.d/20-muyu-suspend.conf \
  /etc/systemd/system/systemd-suspend.service.d/20-muyu-suspend.conf
sudo install -D -m 0644 -o root -g root \
  configs/systemd/user/omarchy-sleep-lock.service.d/10-muyu-wait-logind.conf \
  /etc/systemd/user/omarchy-sleep-lock.service.d/10-muyu-wait-logind.conf
sudo systemctl daemon-reload
sudo systemctl enable muyu-bt-sleep.service
systemctl --user daemon-reload
```

## 3. 空闲节能、防常亮看门狗与电池自动深睡

[空闲电源守护进程](../scripts/muyu-power-guard)与[系统服务](../configs/systemd/system/muyu-power-guard.service)直接通过 Hyprland 的 UNIX 域套接字查询显示器 `dpmsStatus`（无子进程与 PAM 日志刷屏），承担五项职责：

1. DPMS 熄屏期间保持 `power-saver` 与 GPU `500 MHz`，亮屏后自动恢复原性能档与 `1 GHz`；
2. 熄屏待机时若新插入充电器或 USB 供电（`0 -> 1`），自动点亮屏幕并重布防闲置计时器；
3. 检测屏幕常亮但 Wayland `IdleMonitor` 卡在 `idle=true, inIdleCycle=false` 的失步状态，自动调用 `omarchy-shell idle rearm` 恢复闲置计时；
4. 纯电池且未开启防休眠（Stay-Awake）时，从插电待机拔线满 **30 秒**，或自然闲置熄屏后再持续满 **300 秒**（合计 10 分钟无操作），自动触发 `systemctl suspend` 进入内核深睡；
5. 纯电池放电至 `<=3%` 时触发安全关机。

```bash
sudo install -D -m 0755 -o root -g root \
  scripts/muyu-power-guard \
  /usr/local/sbin/muyu-power-guard
sudo install -D -m 0644 -o root -g root \
  configs/systemd/system/muyu-power-guard.service \
  /etc/systemd/system/muyu-power-guard.service
sudo systemctl daemon-reload
sudo systemctl enable --now muyu-power-guard.service
```

## 4. 无密码锁屏时的闲置 DPMS 熄屏与 `idle rearm`

[结构化补丁脚本](../scripts/apply_patches.py)对 `omarchy-system-lock`、`omarchy-system-sleep-lock` 和 `idle/Service.qml` 做了幂等适配：

- 仅当 `omarchy-shell lock lock` 返回 `missing-pam` 时，`omarchy-system-lock` 与 `omarchy-system-sleep-lock` 在关闭屏保后调用 `omarchy-brightness-display off` 切入 DPMS 熄屏并正常返回 `0`；
- `idle/Service.qml` 在 `ShellIpc`（`target: "idle"`）中新增 `rearm` 命令（`omarchy-shell idle rearm`），支持在编程点亮屏幕后短暂翻转 `idleMonitor.enabled` 重新同步 Wayland 闲置状态；
- 若用户接入实体键盘并配置了 `/etc/pam.d/omarchy-lock-password`，脚本自动走上游原生密码锁屏逻辑。

安装与 Pacman 升级自动重打步骤见[桌面触屏与升级防覆盖](desktop.md#升级后自动重打桌面与闲置补丁)。

## 卸载与回退

```bash
sudo systemctl disable --now muyu-power-guard.service muyu-bt-sleep.service
sudo rm -f \
  /etc/systemd/system/muyu-power-guard.service \
  /etc/systemd/system/muyu-bt-sleep.service \
  /etc/systemd/system/systemd-suspend.service.d/20-muyu-suspend.conf \
  /etc/systemd/user/omarchy-sleep-lock.service.d/10-muyu-wait-logind.conf \
  /usr/local/sbin/muyu-power-guard \
  /usr/local/sbin/muyu-bt-sleep \
  /etc/udev/rules.d/99-muyu-wakeup.rules
sudo systemctl daemon-reload
systemctl --user daemon-reload
sudo udevadm control --reload
```

[返回项目主页](../README.md) · [桌面与触屏配置](desktop.md) · [验证范围](validation.md)
