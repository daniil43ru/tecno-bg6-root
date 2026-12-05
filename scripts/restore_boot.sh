#!/usr/bin/env bash
# restore_boot.sh — восстановление раздела boot_a через BootROM/download-режим (Unisoc spd_dump).
#
# Перед запуском:
#   - телефон ВЫКЛЮЧЕН;
#   - зажаты ОБЕ кнопки громкости и подключён USB (держать);
#   - ModemManager остановлен (скрипт делает это сам).
#
# Использование:
#   ./restore_boot.sh                 # стоковый boot_a.img (40 МБ) рядом со скриптом
#   ./restore_boot.sh boot_a_full.img # полный 64 МБ с vbmeta+футером
set -u
cd "$(dirname "$0")" || exit 1

sudo systemctl stop ModemManager ModemManager.service 2>/dev/null || true

IMG="${1:-boot_a.img}"
echo "Восстанавливаю boot_a из: $IMG"

sudo ./spd_dump --wait 60 --verbose 1 timeout 12000 \
  exec_addr 0x65015f08 fdl fdl1-dl.bin 0x65000800 blk_size 0x800 \
  fdl fdl2-dl.bin 0x9efffe00 exec blk_size 0xf800 verbose 1 \
  w boot_a "$IMG" reset
