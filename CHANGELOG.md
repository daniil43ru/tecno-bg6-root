# Changelog

## 2026-12-05
- Публикация руководства по root TECNO Spark Go 2024 (BG6).
- Добавлен `RUNBOOK.md` (пошаговая процедура unlock).
- **Исправление:** актуальный метод root — раздел **`boot_a`** с сохранением OEM-vbmeta и AVB-футера
  (а не `init_boot`, который на этом устройстве полностью нулевой).
- Добавлены скрипты: `scripts/build_image.py`, `scripts/restore_boot.sh`,
  `scripts/flash_fastboot.sh`, `scripts/proxy.py`.
- Зафиксировано: Magisk должен быть версии **30.7** (31.x даёт bootloop/«расширенную установку»).
