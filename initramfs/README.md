# Minimal Initramfs (`pf-initramfs.img`)

`init` brings up the USB composite gadget (`RNDIS` + `ACM /dev/ttyGS0`) early in boot, confirms successful Linux starts to U-Boot (`/bootfat/pf/linux-ok.env`), supports an optional `pf.shell` rescue kernel parameter on `/dev/ttyGS0`, and mounts `LABEL=framroot` before running `switch_root`.

> **Important:** `init` intentionally avoids blocking writes to `/dev/ttyGS0` unless `pf.shell` is requested, allowing standalone AC/wall-powered boot when no USB host is attached.

### Packing `pf-initramfs.img`

Populate a directory (e.g., `rootfs-initramfs/`) with static `armhf` `busybox` (plus standard `/bin`/`/sbin` symlinks) and `blkid`, copy `init` to the root (`chmod 0755 init`), and pack:

```bash
cd rootfs-initramfs
find . | cpio -o -H newc | gzip -9 > ../pf-initramfs.img
```
