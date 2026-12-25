# ACKWS10F boot script (Build-L design). Writes only to SD partition 1.
setenv pf_script L1
setenv pf_mode auto
setenv pf_extlinux /extlinux/extlinux.conf
setenv pf_boots 0
setenv pf_last none

if load mmc 0:1 ${ramdisk_addr_r} /pf/uboot.env; then
	env import -t -r ${ramdisk_addr_r} ${filesize} pf_boots pf_last
fi
if load mmc 0:1 ${ramdisk_addr_r} /pf/linux-ok.env; then
	env import -t -r ${ramdisk_addr_r} ${filesize} pf_ok
fi
if load mmc 0:1 ${ramdisk_addr_r} /uEnv.txt; then
	env import -t -r ${ramdisk_addr_r} ${filesize}
fi

setenv pf_prev_ok no
if test "${pf_ok}" = "${pf_boots}"; then setenv pf_prev_ok yes; fi

setenv pf_next linux
if test "${pf_mode}" = "ums"; then setenv pf_next ums; fi
if test "${pf_mode}" = "auto" -a "${pf_last}" = "linux" -a "${pf_prev_ok}" = "no"; then
	setenv pf_next ums
fi

setexpr pf_boots ${pf_boots} + 1
setenv pf_last ${pf_next}
env export -t ${ramdisk_addr_r} pf_script pf_boots pf_last pf_prev_ok pf_mode
fatwrite mmc 0:1 ${ramdisk_addr_r} /pf/uboot.env ${filesize}
echo "ackws10f: start ${pf_boots} (hex), last confirmed: ${pf_prev_ok}, now: ${pf_next}"

if test "${pf_next}" = "linux"; then
	sysboot mmc 0:1 any ${pxefile_addr_r} ${pf_extlinux}
	setenv pf_last loadfail
	env export -t ${ramdisk_addr_r} pf_script pf_boots pf_last pf_prev_ok pf_mode
	fatwrite mmc 0:1 ${ramdisk_addr_r} /pf/uboot.env ${filesize}
fi

echo "ackws10f: USB disk mode"
