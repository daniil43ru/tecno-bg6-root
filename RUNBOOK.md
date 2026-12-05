# Runbook: разблокировка загрузчика и root TECNO BG6 (Spark Go 2024, UMS9230)

Дополняет `README.md` и разбивает процесс на шаги. **Итоговый рабочий метод для root:**
патч и прошивка раздела **`boot_a`** с обязательным сохранением OEM-vbmeta и AVB-футера.

> ⚠️ Разблокировка загрузчика **сотрёт все данные** (userdata) — это неизбежно.
> Возможен hard brick при сбое на шагах 3–5. Только своё устройство, на свой риск.

## 0. Что подготовлено (хост, безопасно)
- Бэкапы критичных разделов: `pristine/splloader.bin` (256 КБ), `pristine/uboot.bin` (3 МБ = uboot_a),
  `pgpt.bin`, `partition_*.xml`.
- Артефакты unlock в `unlock/`:
  - `u-boot-spl-16k-sign.bin` (62184) — обрезанный оригинальный splloader
  - `spl-unlock.bin` (62184) — патченый payload (вырезана проверка подписи)
  - `uboot_bak.bin` (1093064) — обрезанный uboot
  - `misc-wipe.bin` (2048)
- Рабочий набор FDL (XDA): `fdl1-dl.bin` (59528), `fdl2-dl.bin` (1620120), `fdl2-cboot.bin` (1620120).

## 1. Вход в download-режим (BootROM)
1. Полностью выключить телефон.
2. Зажать **обе** кнопки громкости (Up + Down).
3. Подключить USB, не отпуская кнопки.
4. VMware: **VM → Removable Devices → TECNO … → Connect**.
5. Остановить `ModemManager` (иначе перехватит ttyUSB):
   ```bash
   sudo systemctl stop ModemManager ModemManager.service
   ```
6. Дождаться `1782:4d00` (`bcdDevice 2.02`). Если `ff.ff` — залипший FDL1, полный сброс питания и повтор.

## 2. Шаги unlock (адаптация `unlock_autopatch_9230.bat`)
Базовая команда:
```
spd_dump --wait 600 --verbose 1 timeout 10000 exec_addr 0x65015f08 \
  fdl fdl1-dl.bin 0x65000800 blk_size 0x800 \
  fdl fdl2-dl.bin 0x9efffe00 exec <КОМАНДЫ> reset
```
1. **Бэкап**: `r splloader r splloader_bak r uboot r misc r miscdata`.
2. **Стереть SPL**: `e splloader e splloader_bak`.
3. **Записать cboot в uboot**: `w uboot fdl2-cboot.bin` → reset, ждать ~10 с.
4. **Запустить unlock**: `exec_addr 0x65015f08 fdl spl-unlock.bin 0x65000800` (может понадобиться 2 раза).
5. **Проверка**: `read_part miscdata 8192 64 m.bin` — 64 нуля = locked;
   32 (строка) + 16 (hash) + 16 (hash) = unlocked.
6. **Восстановление**: `w splloader u-boot-spl-16k-sign.bin w uboot uboot_bak.bin w misc misc-wipe.bin`.

Проверка в Android:
```bash
adb shell getprop ro.boot.flash.locked        # 0
adb shell getprop ro.boot.verifiedbootstate   # orange
```

## 3. ROOT после unlock (актуальная схема — `boot_a`!)

> ❗ Важно: **`init_boot_a` на этом устройстве полностью нулевой** — патчить/флешить его нельзя.
> Рабочий раздел — **`boot_a`**. Обычный 40-МБ патч Magisk даёт bootloop, потому что затирает
> OEM-vbmeta по `0x266c000`, а AVB-футер `AVBf` в конце раздела остаётся и указывает в пустоту.
> Подробности — в `README.md` (раздел «Главное открытие»).

Пошагово:
1. Сохранить **полный 64-МБ** дамп `boot_a` (с vbmeta и футером) — он нужен для сборки.
2. Пропатчить **40-МБ** стоковый `boot_a` (Magisk **30.7**):
   ```bash
   BOOTMODE=false OUTFD=1 KEEPVERITY=false bash boot_patch.sh boot_a.img   # -> new-boot.img
   ```
3. Собрать 64-МБ образ, вернув OEM-vbmeta и футер (см. `scripts/build_image.py`).
4. Прошить **только `boot_a`**:
   ```bash
   adb reboot bootloader
   fastboot flash boot_a magisk_full64.img
   fastboot reboot
   ```
5. Установить приложение **Magisk 30.7** (не 31.x!) и выдать `su` «навсегда».

**НИКОГДА** не флешить разделы `vbmeta*`.

## 4. Восстановление стока
См. `scripts/restore_boot.sh` и раздел «Восстановление стока из BootROM» в `README.md`
(выключить, зажать обе громкости + USB, `1782:4d00`, `spd_dump … w boot_a <img> reset`).

## 5. Риски
- Hard brick при сбое на шагах 2.3–2.5 (запись/стирание splloader/uboot).
- Данные будут стёрты (неизбежно при разблокировке).
- При обновлении пакета `tsu` в Termux правку `SU_BINARY_SEARCH` нужно повторять (см. README, Часть 9).
