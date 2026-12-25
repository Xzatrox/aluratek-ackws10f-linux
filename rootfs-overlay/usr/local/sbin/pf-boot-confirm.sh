#!/bin/bash
set -e
SD=""
for d in /sys/block/mmcblk*; do
    [ -e "$d/device/type" ] || continue
    if [ "$(cat "$d/device/type")" = "SD" ]; then
        SD=$(basename "$d")
        break
    fi
done
[ -n "$SD" ] || exit 1
MP=$(mktemp -d /run/pfboot.XXXXXX)
trap 'umount "$MP" 2>/dev/null || true; rmdir "$MP" 2>/dev/null || true' EXIT
mount "/dev/${SD}p1" "$MP"
if [ -f "$MP/pf/uboot.env" ]; then
    pf_boots=$(awk -F= '/^pf_boots=/{gsub(/\r/,"",$2); print $2; exit}' "$MP/pf/uboot.env")
    if [ -n "$pf_boots" ]; then
        cur_ok=""
        [ -f "$MP/pf/linux-ok.env" ] && cur_ok=$(awk -F= '/^pf_ok=/{gsub(/\r/,"",$2); print $2; exit}' "$MP/pf/linux-ok.env")
        if [ "$cur_ok" != "$pf_boots" ]; then
            printf 'pf_ok=%s\n' "$pf_boots" > "$MP/pf/linux-ok.env"
            sync
        fi
    fi
fi
