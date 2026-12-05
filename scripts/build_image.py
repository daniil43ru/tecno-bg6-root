#!/usr/bin/env python3
"""build_image.py — собрать «правильный» 64-МБ образ boot_a для Magisk.

Проблема: обычный патч Magisk обнуляет область vbmeta, а AVB-футер в конце раздела
остаётся и указывает в пустоту -> bootloop. Решение: взять полный стоковый дамп раздела
(с vbmeta и футером), наложить сверху патченный boot и вернуть стоковый OEM-vbmeta.

Использование:
    python3 build_image.py boot_a_full.img new-boot.img boot_a.img out.img

Аргументы:
    boot_a_full.img  полный стоковый дамп раздела boot_a (64 МБ), с AVBf-футером
    new-boot.img     патченный Magisk boot (40 МБ), вывод boot_patch.sh
    boot_a.img       стоковый boot (40 МБ), источник OEM-vbmeta
    out.img          имя результата
"""
import struct
import sys


def main() -> int:
    if len(sys.argv) != 5:
        print(__doc__)
        return 2

    full_path, patch_path, stock_path, out_path = sys.argv[1:5]

    full = bytearray(open(full_path, "rb").read())
    patch = open(patch_path, "rb").read()
    stock = open(stock_path, "rb").read()

    if len(patch) > len(full):
        print("патченный boot больше раздела — что-то не так", file=sys.stderr)
        return 1

    # 1) наложить патченный boot
    full[: len(patch)] = patch

    # 2) прочитать AVB-футер в конце раздела
    off = len(full) - 64
    if bytes(full[off : off + 4]) != b"AVBf":
        print("нет AVBf-футера в конце раздела", file=sys.stderr)
        return 1
    orig, vb_off, vb_sz = struct.unpack_from(">QQQ", full, off + 12)
    print(f"footer: original_image_size={hex(orig)} vbmeta_offset={hex(vb_off)} vbmeta_size={hex(vb_sz)}")

    # 3) вернуть стоковый OEM-vbmeta
    full[vb_off : vb_off + vb_sz] = stock[vb_off : vb_off + vb_sz]

    # контроль
    assert bytes(full[vb_off : vb_off + 4]) == b"AVB0", "vbmeta не на месте"
    assert bytes(full[off : off + 4]) == b"AVBf", "футер не на месте"

    open(out_path, "wb").write(full)
    print(f"готово: {out_path} ({len(full)} байт)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
