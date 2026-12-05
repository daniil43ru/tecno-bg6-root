# Runbook: разблокировка загрузчика TECNO BG6 (Spark Go 2024, UMS9230)

## Что уже сделано (безопасно, хост)
- Бэкапы критичных разделов: `pristine/splloader.bin` (256 КБ), `pristine/uboot.bin` (3 МБ, = uboot_a),
  `pgpt.bin`, `partition_1796483605.xml`.
- Артефакты unlock в `unlock/`:
  - `u-boot-spl-16k-sign.bin` (62184) — обрезанный оригинальный splloader
  - `spl-unlock.bin` (62184) — патченый payload (вырезана проверка подписи)
  - `uboot_bak.bin` (1093064) — обрезанный uboot
  - `misc-wipe.bin` (2048)
- Рабочий набор FDL (XDA): `fdl1-dl.bin` (59528), `fdl2-dl.bin` (1620120), `fdl2-cboot.bin` (1620120).

## Вход в download-режим (делает пользователь)
1. Полностью выключить телефон.
2. Зажать **обе** кнопки громкости (Up + Down).
3. Подключить USB-кабель к ПК, не отпуская кнопки.
4. В VMware: меню **VM → Removable Devices → TECNO … → Connect**.
5. Фоновый цикл `backup_attempt.log` сам поймает BootROM и сделает бэкап.

## Шаги unlock (адаптация unlock_autopatch_9230.bat)
Общая база команды:
```
spd_dump --wait 600 --verbose 1 timeout 10000 exec_addr 0x65015f08 \
  fdl fdl1-dl.bin 0x65000800 blk_size 0x800 \
  fdl fdl2-dl.bin 0x9efffe00 exec <КОМАНДЫ> reset
```
1. **Бэкап**: `r splloader r splloader_bak r uboot r misc r miscdata` (в цикле уже так).
2. **Стереть SPL**: `e splloader e splloader_bak`.
3. **Записать cboot в uboot**: `w uboot fdl2-cboot.bin` → reset, ждать ~10 с.
4. **Запустить unlock**: `exec_addr 0x65015f08 fdl spl-unlock.bin 0x65000800` (может понадобиться 2 раза).
5. **Проверка**: `read_part miscdata 8192 64 m.bin` — 64 нуля = locked; 32 строка + 16 hash + 16 hash = unlocked.
6. **Восстановление**: `w splloader u-boot-spl-16k-sign.bin w uboot uboot_bak.bin w misc misc-wipe.bin`.

## После unlock
- Загрузиться в Android, `adb` → pull `init_boot_a`, патч Magisk, `fastboot flash init_boot`.
- Проверить root (`adb shell su`).

## Риски
- Возможен hard brick при сбое на шагах 3–5.
- Данные будут стёрты (неизбежно при разблокировке).
