# Device Firmware Blobs

Place these files under `/lib/firmware/` on the Debian `armhf` rootfs:

- `esp_init_data.bin` -> `/lib/firmware/esp_init_data.bin` (`128` bytes, ESP8089 RF calibration data from stock Android firmware)
- `silead/gsl1680-aluratek.fw` -> `/lib/firmware/silead/gsl1680-aluratek.fw` (`36,696` bytes, `GSLX680_FW_Juhong101` `1024x640` raw coordinate touchscreen firmware)
