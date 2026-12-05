# Root TECNO Spark Go 2024 (BG6) + Termux

Полное практическое руководство: **разблокировка загрузчика → root через Magisk → Termux**, для
смартфона **TECNO Spark Go 2024 (модель BG6, `BG6-RU`)** на SoC **Unisoc UMS9230 / T606**,
Android 13 (SDK 33), arm64, A/B-слот `a`.

> ⚠️ **Дисклеймер.** Разблокировка загрузчика стирает все данные, а неверные действия с разделами
> могут «окирпичить» устройство. Делайте на свой риск, только на собственном устройстве.
> Перед началом обязательно сделайте бэкап.

---

## Содержание

1. [Характеристики и предпосылки](#1-характеристики-и-предпосылки)
2. [Главное открытие: структура `boot` и AVB](#2-главное-открытие-структура-boot-и-avb)
3. [Что понадобится](#3-что-понадобится)
4. [Режимы устройства и USB-идентификаторы](#4-режимы-устройства-и-usb-идентификаторы)
5. [Часть 1. Разблокировка загрузчика](#часть-1-разблокировка-загрузчика)
6. [Часть 2. Бэкап разделов](#часть-2-бэкап-разделов)
7. [Часть 3. Патч `boot` через Magisk](#часть-3-патч-boot-через-magisk)
8. [Часть 4. Сборка «правильного» 64-МБ образа](#часть-4-сборка-правильного-64-мб-образа)
9. [Часть 5. Прошивка через fastboot](#часть-5-прошивка-через-fastboot)
10. [Часть 6. Приложение Magisk](#часть-6-приложение-magisk)
11. [Часть 7. Восстановление стока из BootROM](#часть-7-восстановление-стока-из-bootrom)
12. [Часть 8. Termux: установка и настройка](#часть-8-termux-установка-и-настройка)
13. [Часть 9. Root в Termux (`tsu`)](#часть-9-root-в-termux-tsu)
14. [Решение проблем (troubleshooting)](#решение-проблем-troubleshooting)
15. [Приложение: адреса и шпаргалка команд](#приложение-адреса-и-шпаргалка-команд)

---

## 1. Характеристики и предпосылки

| Параметр | Значение |
|---|---|
| Устройство | TECNO Spark Go 2024 / BG6 |
| Кодовое имя загрузки | `BG6-F069...` (вариант `BG6-RU`) |
| SoC | Unisoc UMS9230 (T606), arm64 |
| Android | 13 (SDK 33) |
| Разметка | A/B, активный слот `a` |
| Размер `boot_a` | 64 МБ (`0x4000000`) |
| Экран | 720×1612 |

Стоковый загрузчик Tecno **вырезает команды `fastboot flashing unlock`**, поэтому штатно разблокировать
нельзя. Используется публичный эксплойт для Unisoc **CVE-2022-38694** через download/BootROM-режим
(утилита `spd_dump` + FDL-загрузчики).

Проверенные рабочие ресурсы по этой же платформе:
- Гид по UMS9230/T606 + Magisk 30.7: <https://gist.github.com/foxy1402/831dd73bb1d2514f952126b5fb5d7da5>

---

## 2. Главное открытие: структура `boot` и AVB

**Именно из-за этого ловится bootloop.** Раздел `boot_a` — это не «просто boot на 40 МБ», а
**AVB hash-footer образ на весь раздел (64 МБ)**:

```
0x0000000                     boot-контент: header + kernel + ramdisk
   ...                          (в стоке заканчивается на 0x2700000 = 40 МБ)
0x266c000  AVB0               vbmeta-блоб, подписан OEM-ключом Tecno (2304 Б = 0x900)
   ...
0x3ffffc0  AVBf               AVB-футер (последние 64 байта раздела):
                               original_image_size = 0x266c000
                               vbmeta_offset       = 0x266c000
                               vbmeta_size         = 0x900
```

Что происходит при обычном патче Магиском:

1. Magisk берёт образ `boot` (40 МБ), пересобирает его и **обнуляет область vbmeta** (`0x266c000`).
2. Fastboot пишет только ~40 МБ — **футер `AVBf` в конце 64-МБ раздела остаётся на месте**.
3. Загрузчик идёт по футеру на `vbmeta_offset` → а там **пусто** → паника → бесконечная перезагрузка.

> Строка загрузчика `WARNNING: LOCK FLAG IS : UNLOCK, SKIP VERIFY!!!` относится к **флешингу**,
> а не к загрузке. При загрузке валидный (OEM-подписанный) vbmeta **обязателен**. Несовпадение
> digest в разблокированном состоянии допустимо («avb allow verification error in UNLOCK status
> while normal booting»), а **отсутствие vbmeta — нет**.

**Вывод:** патченный образ обязан сохранять стоковый vbmeta по `0x266c000` и футер `AVBf` в конце.
Поэтому собираем образ на **полные 64 МБ**.

---

## 3. Что понадобится

- Linux-хост (проверено на Kali в VMware; проброс USB: *VM → Removable Devices → Connect*).
- `adb`, `fastboot`, `python3`.
- Утилита **`spd_dump`** + `fdl1-dl.bin`, `fdl2-dl.bin` (FDL-загрузчики Unisoc).
- **Magisk 30.7** (APK, универсальная сборка).
- Набор для хостового патча: `magiskboot` (x86_64) + arm64-бинарники
  (`magiskinit`, `magisk`, `init-ld`, `busybox`) + `stub.apk` + `boot_patch.sh`.
- Полные дампы стоковых разделов (сделаем в Части 2).

> ⚠️ **Не обновляйте Magisk до 31.x** на этом образе и **никогда не флешьте разделы `vbmeta*`**.

---

## 4. Режимы устройства и USB-идентификаторы

| Режим | Как войти | VID:PID |
|---|---|---|
| Android (adb) | обычная загрузка | `1782:4003` / `18d1:4ee8` |
| Bootloader (fastboot) | `adb reboot bootloader` | `18d1:4ee0` |
| Download/BootROM | выключить, зажать **обе** кнопки громкости + USB | `1782:4d00` |

Признак хорошего BootROM: `lsusb` показывает `bcdDevice 2.02`. Если `ff.ff` — залипший FDL1,
нужен полный сброс питания и повтор.

**Важно:** перед BootROM обязательно остановите `ModemManager` — он перехватывает `ttyUSB` и рвёт сессию:

```bash
sudo systemctl stop ModemManager ModemManager.service
```

---

## Часть 1. Разблокировка загрузчика

Штатный путь недоступен (команды unlock вырезаны), поэтому используется эксплойт **CVE-2022-38694**
через download-режим. Общая схема:

1. Установить Android Platform Tools, подготовить `spd_dump` и FDL-файлы.
2. Перевести телефон в **BootROM** (выключить, зажать обе громкости + подключить USB, держать).
3. Остановить `ModemManager`.
4. Выполнить разблокировку по методике из гида (ссылка в разделе 1) — утилита поднимает FDL1/FDL2
   и запускает payload, снимающий OEM-lock.

После разблокировки проверяем в Android:

```bash
adb shell getprop ro.boot.flash.locked        # 0
adb shell getprop ro.boot.verifiedbootstate   # orange
```

> ⚠️ Разблокировка **сотрёт все данные** (userdata). Это ожидаемо.

---

## Часть 2. Бэкап разделов

Перед любыми изменениями сохраняем критичные разделы через download-режим. Пример командной строки
`spd_dump` (адреса под наш чип):

```bash
sudo ./spd_dump --wait 60 --verbose 1 timeout 12000 \
  exec_addr 0x65015f08 fdl fdl1-dl.bin 0x65000800 blk_size 0x800 \
  fdl fdl2-dl.bin 0x9efffe00 exec blk_size 0xf800 verbose 1 \
  r boot_a /path/to/boot_a_full.img \
  r misc /path/to/misc.bin \
  r splloader /path/to/splloader.bin \
  r uboot /path/to/uboot.bin \
  r pgpt /path/to/pgpt.bin \
  reset
```

Сохраните как минимум: **`boot_a` (полные 64 МБ!)**, `misc`, `splloader`, `uboot`, `pgpt`.

> `FDL2: incompatible partition` в логе — норма, не ошибка.

---

## Часть 3. Патч `boot` через Magisk

Патчим **40-МБ стоковый `boot_a`** (boot-контент без области vbmeta). Удобно делать на хосте,
без запуска приложения на телефоне.

1. Распакуйте набор для патча: `magiskboot` (x86_64), arm64 `magiskinit`/`magisk`/`init-ld`/`busybox`,
   `stub.apk`, `boot_patch.sh`.
2. Запустите:

```bash
BOOTMODE=false OUTFD=1 KEEPVERITY=false bash boot_patch.sh boot_a.img
# результат: new-boot.img
```

3. Проверьте результат:
   - ядро (`kernel`) идентично стоковому;
   - `.backup/init.xz` распаковывается в тот же стоковый `init`;
   - бинарники Magisk в ramdisk — arm64.

> ⚠️ На этом этапе `new-boot.img` ещё **не подходит для прошивки**: в нём нет vbmeta и футера.
> Нужна Часть 4.

---

## Часть 4. Сборка «правильного» 64-МБ образа

Берём полный стоковый `boot_a_full.img` (64 МБ, с vbmeta и футером) и «накладываем» патченный boot,
возвращая OEM-vbmeta и футер на место:

```python
# build_image.py
import struct

full  = bytearray(open('boot_a_full.img','rb').read())   # 64 МБ сток
patch = open('new-boot.img','rb').read()                 # патченный boot (40 МБ)
stock = open('boot_a.img','rb').read()                   # стоковый boot (40 МБ)

# 1) вписываем патченный boot в начало раздела
full[:len(patch)] = patch

# 2) читаем AVB-футер в конце раздела
off = len(full) - 64
assert bytes(full[off:off+4]) == b'AVBf', 'нет AVBf-футера'
orig, vb_off, vb_sz = struct.unpack_from('>QQQ', full, off + 12)

# 3) возвращаем стоковый OEM-vbmeta на место
full[vb_off:vb_off+vb_sz] = stock[vb_off:vb_off+vb_sz]

open('magisk_full64.img','wb').write(full)               # готовый образ
print('ok, vbmeta @', hex(vb_off), 'size', hex(vb_sz), 'footer @', hex(off))
```

Ожидаемые значения (наш случай): `vbmeta_offset = 0x266c000`, `vbmeta_size = 0x900`,
`footer @ 0x3ffffc0`.

Проверки после сборки:

```python
full[vb_off:vb_off+4] == b'AVB0'     # vbmeta на месте
full[off:off+4] == b'AVBf'           # футер на месте
full[0x1000:0x1000+KLEN] == stock[...]  # kernel идентичен
```

---

## Часть 5. Прошивка через fastboot

Флешим **только `boot_a`** (не `boot`!) и **только** наш полный образ:

```bash
adb reboot bootloader

# при необходимости — дождаться fastboot:
fastboot devices

fastboot flash boot_a magisk_full64.img     # именно boot_a
fastboot reboot
```

> ⚠️ **НИКОГДА не флешьте `vbmeta` и `vbmeta_*` на этом устройстве** — это паника/зависание.
> Прошивка только `boot_a` обязательна, иначе получите `Write img fail!`.

После загрузки:

```bash
adb shell getprop sys.boot_completed          # 1
adb shell su -c id                            # uid=0(root) context=u:r:magisk:s0
```

---

## Часть 6. Приложение Magisk

Установите **приложение Magisk 30.7** (версия приложения должна совпадать с версией демона):

```bash
adb install -r Magisk-v30.7.apk
```

- Приложение 31.x покажет «Требуется расширенная установка» и не даст `su` — **не ставьте 31.x**.
- При первом `su` выдайте запрос «Разрешить навсегда».

> ⚠️ Не используйте в приложении «Удаление Magisk → Восстановить образы»: оно вернёт только
> 40 МБ boot без vbmeta/футера → снова bootloop. Для отката используйте Часть 7.

---

## Часть 7. Восстановление стока из BootROM

Если что-то пошло не так:

1. Выключить телефон полностью.
2. Зажать **обе** кнопки громкости и подключить USB (держать).
3. Дождаться `1782:4d00` (`bcdDevice 2.02`), `ModemManager` уже остановлен.
4. Запустить восстановление:

```bash
# стоковый boot_a (40 МБ)
./restore_boot.sh

# или полный 64 МБ (с vbmeta и футером)
./restore_boot.sh /path/to/boot_a_full.img
```

Скрипт `restore_boot.sh`:

```bash
#!/usr/bin/env bash
set -u
cd "$(dirname "$0")" || exit 1
sudo systemctl stop ModemManager ModemManager.service 2>/dev/null || true
IMG="${1:-boot_a.img}"
sudo ./spd_dump --wait 60 --verbose 1 timeout 12000 \
  exec_addr 0x65015f08 fdl fdl1-dl.bin 0x65000800 blk_size 0x800 \
  fdl fdl2-dl.bin 0x9efffe00 exec blk_size 0xf800 verbose 1 \
  w boot_a "$IMG" reset
```

Признак успеха: `Write Part Done: boot_a, target: 0x2700000, written: 0x2700000` и уход в `reset`.

---

## Часть 8. Termux: установка и настройка

### 8.1 Установка

Ставьте официальный APK (не из Play Store):

```bash
# официальный релиз termux-app arm64
adb install -r termux-app_v0.118.3+github-debug_arm64-v8a.apk
```

Сверяйте SHA-256 с файлом `...sha256sums` из релиза.

### 8.2 Доступ к памяти

```bash
adb shell pm grant com.termux android.permission.READ_EXTERNAL_STORAGE
adb shell pm grant com.termux android.permission.WRITE_EXTERNAL_STORAGE
```

Внутри Termux создаются стандартные ссылки (аналог `termux-setup-storage`):

```
~/storage/shared -> /storage/emulated/0
~/storage/downloads, dcim, pictures, music, movies, documents
```

### 8.3 Пакеты

В самом Termux:

```bash
pkg update && pkg upgrade -y
pkg install -y git python nano openssh
pkg install -y root-repo
pkg install -y tsu
```

Проверено: `git` 2.56.1, `python` 3.14.10, `nano` 9.3, `openssh` 10.6p2.

> Если у телефона нет интернета, можно временно пробросить сеть с хоста через reverse-tethering:
> `adb reverse tcp:8080 tcp:8080` + HTTP/HTTPS-прокси на хосте, а в Termux указать
> `export http_proxy=http://127.0.0.1:8080 https_proxy=http://127.0.0.1:8080`.

---

## Часть 9. Root в Termux (`tsu`)

`tsu` даёт root-шелл внутри Termux (`tsu`, выход — `exit`).

**Нюанс этого устройства:** Magisk держит `su` в `/system_ext/bin/su`, а `tsu` ищет только
`/system/bin/su` и `/system/xbin/su`. Поэтому нужно добавить путь:

```bash
# (root) добавить /system_ext/bin/su в поиск внутри tsu
su -c 'cp -f /data/data/com.termux/files/usr/bin/tsu{,.bak}'
su -c "sed -i 's#(\"/system/xbin/su\" \"/system/bin/su\")#(\"/system/xbin/su\" \"/system/bin/su\" \"/system_ext/bin/su\")#' \
       /data/data/com.termux/files/usr/bin/tsu"
```

Либо добавить симлинк:

```bash
su -c 'ln -sf /system_ext/bin/su /data/data/com.termux/files/usr/bin/su'
```

Разрешите UID Termux в Magisk (Superuser → «Разрешить навсегда»), либо заранее:

```bash
su -c 'magisk --sqlite "INSERT OR REPLACE INTO policies VALUES (10186,2,0,1,1);"'
# 10186 — UID com.termux (узнать: adb shell dumpsys package com.termux | grep userId)
```

Проверка:

```bash
printf 'id\nexit\n' | tsu     # uid=0(root) ... context=u:r:magisk:s0
```

> При обновлении пакета `tsu` правку `SU_BINARY_SEARCH` нужно повторить.

---

## Решение проблем (troubleshooting)

| Симптом | Причина / решение |
|---|---|
| Бесконечная перезагрузка после прошивки | Образ без OEM-vbmeta/футера. Соберите полный 64-МБ образ (Часть 4). |
| `Write img fail!` / `fastboot flash boot` | Флешьте `boot_a`, а не `boot`. |
| `fastboot devices` пусто | Дождитесь `18d1:4ee0`, перезагрузите в bootloader заново. |
| BootROM не ловится (`ff.ff`) | Завис FDL1 → полный сброс питания, зажать обе громкости + USB. |
| Сессия download рвётся | Остановите `ModemManager`; VM → подключить USB-устройство. |
| Magisk app просит «расширенную установку», `su` не работает | Версия приложения ≠ демона. Поставьте приложение **30.7**. |
| `tsu`: «No superuser binary detected» | `su` в `/system_ext/bin/su` — поправьте `SU_BINARY_SEARCH` (Часть 9). |
| `pkg`/`python3` не найдены в Termux после `run-as` | Нужен корректный env (`PREFIX`, `PATH`, `LD_LIBRARY_PATH`) — в самом приложении всё ок. |

---

## Приложение: адреса и шпаргалка команд

**Адреса для `spd_dump`:**
- FDL1: `0x65000800`
- FDL2: `0x9efffe00`
- exec_addr: `0x65015f08`
- `blk_size` для FDL2: `0x800` (загрузка), `0xf800` (чтение/запись)

**AVB `boot_a`:**
- `original_image_size = 0x266c000` (40 288 256)
- `vbmeta_offset = 0x266c000`, `vbmeta_size = 0x900`
- футер `AVBf` @ `0x3ffffc0`

**Быстрая прошивка:**

```bash
adb reboot bootloader
fastboot flash boot_a magisk_full64.img
fastboot reboot
```

**Проверка root:**

```bash
adb shell su -c 'id; magisk -v'
```

---

## Файлы репозитория

| Файл | Назначение |
|---|---|
| `README.md` | основное руководство |
| `RUNBOOK.md` | пошаговая процедура разблокировки загрузчика и root |
| `CHANGELOG.md` | история изменений |
| `scripts/build_image.py` | сборка «правильного» 64-МБ образа `boot_a` (OEM-vbmeta + AVB-футер) |
| `scripts/restore_boot.sh` | восстановление `boot_a` из BootROM |
| `scripts/flash_fastboot.sh` | прошивка `boot_a` через fastboot |
| `scripts/proxy.py` | HTTP/HTTPS-прокси для reverse-tethering Termux |
| `LICENSE` | MIT |

---

## Лицензия

Текст руководства можно распространять на условиях **CC BY 4.0** или **MIT** (на ваш выбор).
Magisk — отдельный проект (John Wu и сообщество), см. его лицензию.
