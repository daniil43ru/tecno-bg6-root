#!/usr/bin/env bash
# flash_fastboot.sh — прошить образ в boot_a через fastboot загрузчика.
#
# Перед запуском переведите телефон в bootloader: adb reboot bootloader
# ВАЖНО: НИКОГДА не флешить разделы vbmeta* на этом устройстве.
#
# Использование:
#   ./flash_fastboot.sh magisk_full64.img
set -u

IMG="${1:-magisk_full64.img}"

echo "Жду fastboot..."
dev=""
for _ in $(seq 1 30); do
  dev=$(fastboot devices 2>/dev/null | head -1)
  [ -n "$dev" ] && { echo "fastboot: $dev"; break; }
  sleep 1
done
[ -z "$dev" ] && { echo "fastboot не найден"; exit 1; }

echo "Прошиваю boot_a из: $IMG"
fastboot flash boot_a "$IMG" || exit 1
fastboot reboot
