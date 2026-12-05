# Скрипты

Вспомогательные скрипты для процедуры из [README](../README.md). Проверялись на Kali Linux
(VMware, проброс USB) с TECNO BG6 / Unisoc UMS9230.

**Что должно быть в системе:** `python3`, `adb`, `fastboot`, `spd_dump`, файлы `fdl1-dl.bin` и
`fdl2-dl.bin`, `sudo`. Скрипты из BootROM (`restore_boot.sh`) запускаются из каталога, где лежат
`spd_dump` и FDL-файлы.

---

## build_image.py

Собирает «правильный» 64-МБ образ раздела `boot_a`: накладывает патченный Magisk boot на полный
стоковый дамп, возвращает OEM-vbmeta и проверяет AVB-футер.

```bash
python3 build_image.py <boot_a_full.img> <new-boot.img> <boot_a.img> <out.img>
```

| Аргумент | Что это |
|---|---|
| `boot_a_full.img` | полный стоковый дамп раздела, 64 МиБ, с `AVBf`-футером |
| `new-boot.img` | вывод `boot_patch.sh` (патченный boot, ~40 МиБ) |
| `boot_a.img` | стоковый boot 40 МиБ — источник OEM-vbmeta |
| `out.img` | куда сохранить результат |

```bash
python3 build_image.py boot_a_full.img new-boot.img boot_a.img magisk_full64.img
# footer: original_image_size=0x266c000 vbmeta_offset=0x266c000 vbmeta_size=0x900
# готово: magisk_full64.img (67108864 байт)
```

Скрипт падает с ошибкой, если в конце раздела нет `AVBf`, если патченный boot больше раздела или
если после сборки `vbmeta`/футер оказались не на месте.

---

## restore_boot.sh

Восстановление `boot_a` через BootROM (download-режим), когда телефон не грузится.

```bash
sudo ./restore_boot.sh                  # стоковый boot_a.img (40 МиБ)
sudo ./restore_boot.sh boot_a_full.img  # полный 64 МиБ, с vbmeta и футером
```

Перед запуском:

1. Выключить телефон.
2. Зажать **обе** кнопки громкости и подключить USB, не отпуская.
3. Дождаться `1782:4d00` (`bcdDevice 2.02`) в `lsusb`.

Скрипт сам останавливает `ModemManager`, поднимает FDL1/FDL2 и пишет раздел. Признак успеха:

```
Write Part Done: boot_a, target: 0x2700000, written: 0x2700000
```

---

## flash_fastboot.sh

Прошивка готового образа в `boot_a` через fastboot.

```bash
adb reboot bootloader
./flash_fastboot.sh magisk_full64.img
```

Скрипт до 30 секунд ждёт появления устройства в `fastboot devices`, затем выполняет
`fastboot flash boot_a` и `fastboot reboot`.

> **Не** используйте `fastboot flash boot` и **никогда** не флешьте `vbmeta*` — только `boot_a`.

---

## proxy.py

Минимальный HTTP/HTTPS(CONNECT)-прокси, чтобы дать телефону интернет через хост
(reverse-tethering), если у Termux нет сети.

```bash
# на хосте, который в интернете:
python3 proxy.py 8080

# пробросить порт на телефон:
adb reverse tcp:8080 tcp:8080

# внутри Termux:
export http_proxy=http://127.0.0.1:8080
export https_proxy=http://127.0.0.1:8080
pkg update
```

Прокси слушает только `127.0.0.1` и не требует авторизации — не выставляйте его в сеть.
