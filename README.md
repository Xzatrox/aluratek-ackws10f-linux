# Aluratek ACKWS10F / AWFC10F — Mainline Linux (SD-Boot) & Home Assistant Kiosk

<a href="https://www.buymeacoffee.com/xzatrox"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="42" /></a>

Run **mainline Linux (`6.12`) + Debian 12 (`bookworm`, `armhf`)** cleanly from a microSD card on the **Aluratek ACKWS10F / AWFC10F** 10.1" digital photo frame (Allwinner A33, 1 GB DDR3, Mali-400 MP2) **without modifying the internal eMMC** — removing the SD card boots straight back into stock Android 6.0.1.

## What Works
- **Non-destructive SD boot:** Internal eMMC (`mmc2`) is disabled in both U-Boot and Linux DTs.
- **Standalone & USB-connected boot:** Boots untethered on power alone, and exposes USB `RNDIS` (`192.168.7.2` with DHCP) + `ACM` (`/dev/ttyGS0`) when plugged into a PC.
- **U-Boot `v2025.07`:** Fixed 1 GB DDR3 init (`432 MHz` / `ZQ 15291`), safe non-hanging DRAM retry & fixed-geometry path, pinless `uart0` (avoiding `PF2`/`PF4` SD pinmux conflict), automatic UMS fallback recovery (`boot.scr`).
- **MIPI-DSI Display:** `RJ101ML001HK32KA` (`JD9365DA-H3`, `800×1280` 4-lane MIPI-DSI, rotated to `1280×800` landscape in Xorg), PWM backlight (`PH0`) + enable (`PL4`).
- **GPU Acceleration (Xorg):** Mali-400 MP2 via Mesa `lima` (`AccelMethod "glamor"`).
- **Touchscreen (`silead_ts` / GSL1680):** Calibrated (`1024×640` raw coordinates + X11 `TransformationMatrix`), 4-byte `0xbc` reset fix, coordinate clamping, and 3 s ESD fault-recovery watchdog.
- **Accelerometer (`da280`):** MiraMEMS DA280 3-axis accelerometer on `i2c-1` (`0x27`), exposed via Linux IIO (`/sys/bus/iio/devices/`) and `:8080` HTTP API (`?cmd=accel`, `?cmd=rotate&val=...`).
- **Wi-Fi (`esp8089` SDIO):** Stock-extracted ESP8089 firmware + udev power-save disable (`iw dev wlan0 set power_save off`).
- **Kiosk Stack:** Openbox + Firefox ESR (`layout.frame_rate=30`, RAM/surface caches + `96M` `tmpfs` HTTP cache) + `onboard` auto-showing on-screen keyboard + `edge-nav.py` swipe gestures + `:8080` HTTP control endpoint (`frame-control.py`) + Home Assistant **MQTT Discovery** agent (`frame-mqtt-agent.py`).

## Hardware Map (Verified from Stock `script.bin`)
| Subsystem | Details |
| :--- | :--- |
| **SoC / GPU / RAM** | Allwinner A33 (`sun8i-a33`), Quad Cortex-A7 (`1008 MHz`), Mali-400 MP2, 1 GB DDR3 (`16-bit`, `1 rank`) |
| **PMIC** | AXP22x on RSB (`PL00`/`PL01`), `dcdc1=3.3V`, `dcdc2/3=1.2V`, `dcdc5=1.35V` |
| **microSD (`mmc0`)** | `PF0..PF5`, CD = `PB4`, supply = `axp22_dcdc1` (shares `PF2`/`PF4` with UART0, hence pinless console) |
| **Display (`dsi`)** | `RJ101ML001HK32KA` (`jd9365da`), `800×1280`, reset = `PL5`, power = `axp22_dc1sw`, BL enable = `PL4`, PWM0 = `PH0` (`50 kHz`) |
| **Touch (`i2c0 @ 0x40`)** | Silead GSL1680 (`gsl1680-aluratek.fw`), IRQ = `PB5` (`RISING`), wake = `PH1`, supply = `axp22_ldoio1` |
| **Accelerometer (`i2c1 @ 0x27`)** | MiraMEMS DA280 3-axis 14-bit accelerometer (`miramems,da280` -> `da280.ko` IIO device) |
| **Wi-Fi (`mmc1`)** | Espressif ESP8089 SDIO, `chip_en = PL6`, `wl_reg_on = PL11`, `wl_host_wake = PL7`, `dldo2 = 3.3V` |
| **eMMC (`mmc2`)** | Disabled in both U-Boot and Linux DTs (stock Android 6.0.1 left intact) |

---

## Repository Layout
```
├── u-boot/          # U-Boot v2025.07 patch, defconfig, board DTS, boot.cmd / extlinux / uEnv
├── linux/           # Linux 6.12 patch, ESP8089 driver patch, defconfig, board DTS, panel init doc
├── initramfs/       # Standalone-safe early USB gadget + rootfs switch_root /init
├── firmware/        # GSL1680 touchscreen & ESP8089 calibration blobs
└── rootfs-overlay/  # Debian bookworm armhf Xorg, systemd, udev, networkd, Firefox & kiosk configs
```

---

## Building from Source (on `armhf` or cross-compiling with `arm-linux-gnueabihf-`)

### 1. Build U-Boot (`v2025.07`)
```bash
git clone --depth 1 --branch v2025.07 https://source.denx.de/u-boot/u-boot.git u-boot-2025
cd u-boot-2025
git apply ../u-boot/patches/0001-aluratek-awfc10f-u-boot-2025.07.patch
cp ../u-boot/dts/sun8i-a33-aluratek-awfc10f.dts arch/arm/dts/
cp ../u-boot/configs/aluratek_awfc10f_defconfig configs/
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- aluratek_awfc10f_defconfig
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- -j$(nproc)
# Compile boot script:
mkimage -C none -A arm -T script -d ../u-boot/boot/boot.cmd boot.scr
```
Output bootloader image: `u-boot-sunxi-with-spl.bin`.

### 2. Build Linux (`6.12`) & ESP8089 Wi-Fi module
```bash
git clone --depth 1 --branch v6.12 https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git linux-6.12
cd linux-6.12
git apply ../linux/patches/0001-aluratek-awfc10f-linux-6.12.patch
cp ../linux/dts/sun8i-a33-aluratek-awfc10f.dts arch/arm/boot/dts/allwinner/
cp ../linux/configs/defconfig arch/arm/configs/aluratek_awfc10f_defconfig
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- aluratek_awfc10f_defconfig
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- -j$(nproc) zImage dtbs modules
```
Build the out-of-tree `esp8089.ko` driver (`al177/esp8089` base commit `4865180`):
```bash
git clone https://github.com/al177/esp8089.git && cd esp8089
git checkout 4865180
git apply ../linux/patches/0002-esp8089-awfc10f-full-with-fw.patch
make KSRC=../linux-6.12 ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- -j$(nproc)
```

---

## SD Card Layout & Installation
1. Partition an SD card (`MBR`):
   - **Partition 1** (starting at sector `2048` / `1 MiB`+, e.g. `256 MiB`, FAT32): copy `zImage`, `sun8i-a33-aluratek-awfc10f.dtb` as `frame.dtb`, `pf-initramfs.img`, `boot.scr`, `uEnv.txt`, and `extlinux/extlinux.conf`.
   - **Partition 2** (`ext4`, labeled `framroot`): Debian 12 (`bookworm`, `armhf`) rootfs (`debootstrap --arch=armhf bookworm`).
2. Flash SPL + U-Boot at sector `16` (`8 KiB`):
   ```bash
   dd if=u-boot-sunxi-with-spl.bin of=/dev/sdX bs=1024 seek=8 conv=fsync
   ```
3. Install kernel modules (`make modules_install INSTALL_MOD_PATH=...`), copy `esp8089.ko` (`depmod -b ... 6.12.0-dirty`), copy `firmware/` to `/lib/firmware/`, and overlay `rootfs-overlay/` onto Partition 2.
4. Install required Debian packages in the rootfs:
   `xserver-xorg-core xserver-xorg-video-modesetting xinit openbox firefox-esr onboard python3-evdev python3-tk python3-paho-mqtt xdotool x11-xserver-utils libgl1-mesa-dri libegl-mesa0 libgbm1 libgles2 libglx-mesa0 wpasupplicant iw curl dbus-x11 at-spi2-core`
5. Configure your local Wi-Fi, kiosk URL, and optional Home Assistant MQTT Discovery on Partition 2:
   - Copy `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf.example` -> `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf` (`chmod 600`)
   - Copy `/etc/default/kiosk.example` -> `/etc/default/kiosk` and update `/root/.ff-kiosk/user.js` homepage if needed.
   - *(Optional HA Device integration)* Copy `/etc/default/frame-mqtt.example` -> `/etc/default/frame-mqtt` (`chmod 600`) and enable `frame-mqtt.service` to auto-register the frame in Home Assistant with backlight slider, rotation selector, reload/reboot buttons, accelerometer orientation, Wi-Fi RSSI, RAM/disk/CPU/uptime sensors.
   - Enable services: `kiosk.service`, `pf-boot-confirm.service`, `systemd-networkd.service`, `wpa_supplicant@wlan0.service`, `ssh.service`, and `frame-mqtt.service`.

---

## Recovery & Tips
- **USB Mass Storage (UMS) fallback:** Set `pf_mode=ums` in `/boot/uEnv.txt` (or `pf_mode=auto` to auto-enter UMS if a boot fails before `pf-boot-confirm.service` runs) to expose the SD card directly as a USB drive to a host PC.
- **USB SSH:** When plugged into a PC via USB OTG, the frame enumerates RNDIS Ethernet at `192.168.7.2`.
- **HTTP control API (`:8080`):** Supports `GET /?cmd=back|forward|reload|home|restart|reboot|status|accel`, `GET /?cmd=brightness&val=0..10`, and `GET /?cmd=rotate&val=left|right|normal|inverted`.
- **Hardware caveat:** Similar retail/white-label frames (`PF1007L`, `BIUFRAME`, `AEEZO`) sometimes ship different SoCs (Rockchip RK3126) or panel/touch variants — verify `Allwinner A33` (`sunxi-fel` `1f3a:efe8` / Android `ro.product.board=astar`) before assuming compatibility.

## Licenses
Kernel and U-Boot patches/DTS files follow their upstream `GPL-2.0` license; ESP8089 driver modifications follow the upstream `esp8089` license. Helper scripts and configuration overlays in `rootfs-overlay/` and `initramfs/` are provided under the MIT License unless noted otherwise.
