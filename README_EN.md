# Root TECNO Spark Go 2024 (BG6) + Termux

[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Android](https://img.shields.io/badge/Android-13%20(SDK%2033)-3DDC84)](https://developer.android.com/about/versions/13)
[![SoC](https://img.shields.io/badge/SoC-Unisoc%20UMS9230-orange)](https://www.unisoc.com/)
[![Magisk](https://img.shields.io/badge/Magisk-30.7-blue)](https://github.com/topjohnwu/Magisk)
[![Device](https://img.shields.io/badge/Device-TECNO%20BG6-lightgrey)]()

**English** · [Русская версия](README.md)

A complete, field-tested guide: **bootloader unlock → Magisk root → Termux**, for the
**TECNO Spark Go 2024 (model BG6, `BG6-RU`)** on **Unisoc UMS9230 / T606**, Android 13 (SDK 33),
arm64, A/B layout with active slot `a`.

> ⚠️ **Disclaimer.** Unlocking the bootloader wipes all data, and wrong operations on partitions
> can brick the device. Do this at your own risk, on your own device only.
> Make a backup before you start.

---

## TL;DR — five steps

| # | What | Where |
|---|---|---|
| 1 | Unlock the bootloader through BootROM (`spd_dump` + FDL, CVE-2022-38694) | [Part 1](#part-1-bootloader-unlock) |
| 2 | Dump the full `boot_a` (64 MiB), `splloader`, `uboot`, `pgpt`, `misc` | [Part 2](#part-2-partition-backup) |
| 3 | Patch the 40-MiB `boot_a` with Magisk 30.7 (`boot_patch.sh`) | [Part 3](#part-3-patching-boot-with-magisk) |
| 4 | Build the 64-MiB image: patched boot + stock vbmeta + `AVBf` footer | [Part 4](#part-4-building-the-correct-64-mib-image), `scripts/build_image.py` |
| 5 | Flash **`boot_a` only** and reboot | [Part 5](#part-5-flashing-via-fastboot) |

What people break most often: **flash `boot_a`, not `boot`**; the image must be **64 MiB**
(with OEM vbmeta and the footer); Magisk must be **30.7**; never touch `vbmeta*`.

If the phone does not boot — go straight to [Part 7](#part-7-stock-restore-from-bootrom).

---

## Contents

1. [Specs and background](#1-specs-and-background)
2. [Key finding: `boot` layout and AVB](#2-key-finding-boot-layout-and-avb)
3. [Requirements](#3-requirements)
4. [Device modes and USB IDs](#4-device-modes-and-usb-ids)
5. [Part 1. Bootloader unlock](#part-1-bootloader-unlock)
6. [Part 2. Partition backup](#part-2-partition-backup)
7. [Part 3. Patching `boot` with Magisk](#part-3-patching-boot-with-magisk)
8. [Part 4. Building the correct 64-MiB image](#part-4-building-the-correct-64-mib-image)
9. [Part 5. Flashing via fastboot](#part-5-flashing-via-fastboot)
10. [Part 6. Magisk app](#part-6-magisk-app)
11. [Part 7. Stock restore from BootROM](#part-7-stock-restore-from-bootrom)
12. [Part 8. Termux: install and setup](#part-8-termux-install-and-setup)
13. [Part 9. Root inside Termux (`tsu`)](#part-9-root-inside-termux-tsu)
14. [Troubleshooting](#troubleshooting)
15. [Appendix: addresses and command cheat sheet](#appendix-addresses-and-command-cheat-sheet)
16. [Partition layout (GPT)](#16-partition-layout-gpt)
17. [Checklist](#17-checklist)

---

## 1. Specs and background

| Parameter | Value |
|---|---|
| Device | TECNO Spark Go 2024 / BG6 |
| Boot codename | `BG6-F069...` (variant `BG6-RU`) |
| SoC | Unisoc UMS9230 (T606), arm64 |
| Android | 13 (SDK 33) |
| Layout | A/B, active slot `a` |
| `boot_a` size | 64 MiB (`0x4000000`) |
| Display | 720×1612 |

TECNO's stock bootloader **strips `fastboot flashing unlock` commands**, so the official path is
unavailable. Instead we use the public Unisoc exploit **CVE-2022-38694** through download/BootROM
mode (`spd_dump` + FDL loaders).

Verified working resources for the same platform:
- UMS9230/T606 + Magisk 30.7 guide: <https://gist.github.com/foxy1402/831dd73bb1d2514f952126b5fb5d7da5>

---

## 2. Key finding: `boot` layout and AVB

**This is exactly why people get a bootloop.** The `boot_a` partition is not "just a 40-MiB boot
partition" — it is an **AVB hash-footer image covering the whole 64-MiB partition**:

```
0x0000000                     boot content: header + kernel + ramdisk
   ...                          (stock ends at 0x2700000 = 40 MiB)
0x266c000  AVB0               vbmeta blob, signed with the TECNO OEM key (2304 B = 0x900)
   ...
0x3ffffc0  AVBf               AVB footer (last 64 bytes of the partition):
                               original_image_size = 0x266c000
                               vbmeta_offset       = 0x266c000
                               vbmeta_size         = 0x900
```

What a normal Magisk patch does:

1. Magisk takes the `boot` image (40 MiB), rebuilds it and **zeroes the vbmeta area** (`0x266c000`).
2. Fastboot writes only ~40 MiB — the **`AVBf` footer at the end of the 64-MiB partition stays**.
3. The bootloader follows the footer to `vbmeta_offset`, finds **empty space** → panic → bootloop.

> The bootloader line `WARNNING: LOCK FLAG IS : UNLOCK, SKIP VERIFY!!!` refers to **flashing**,
> not booting. At boot time a valid (OEM-signed) vbmeta is **mandatory**. A digest mismatch in the
> unlocked state is tolerated ("avb allow verification error in UNLOCK status while normal
> booting"), but a **missing vbmeta is not**.

**Conclusion:** the patched image must keep the stock vbmeta at `0x266c000` and the `AVBf` footer
at the end. That is why we build the image on the **full 64 MiB**.

---

## 3. Requirements

- A Linux host (tested on Kali in VMware; USB passthrough: *VM → Removable Devices → Connect*).
- `adb`, `fastboot`, `python3`.
- **`spd_dump`** plus `fdl1-dl.bin`, `fdl2-dl.bin` (Unisoc FDL loaders).
- **Magisk 30.7** (APK, universal build).
- Host-side patch kit: `magiskboot` (x86_64) + arm64 binaries
  (`magiskinit`, `magisk`, `init-ld`, `busybox`) + `stub.apk` + `boot_patch.sh`.
- Full stock partition dumps (Part 2).

> ⚠️ **Do not upgrade Magisk to 31.x** on this image, and **never flash `vbmeta*` partitions**.

---

## 4. Device modes and USB IDs

| Mode | How to enter | VID:PID |
|---|---|---|
| Android (adb) | normal boot | `1782:4003` / `18d1:4ee8` |
| Bootloader (fastboot) | `adb reboot bootloader` | `18d1:4ee0` |
| Download/BootROM | power off, hold **both** volume buttons + plug USB | `1782:4d00` |

A healthy BootROM shows `bcdDevice 2.02` in `lsusb`. If it shows `ff.ff`, FDL1 is stuck — do a full
power cycle and retry.

**Important:** stop `ModemManager` before BootROM — it grabs `ttyUSB` and kills the session:

```bash
sudo systemctl stop ModemManager ModemManager.service
```

---

## Part 1. Bootloader unlock

The official path is unavailable (unlock commands stripped), so the **CVE-2022-38694** exploit is
used through download mode. The overall flow:

1. Install Android Platform Tools, prepare `spd_dump` and FDL files.
2. Put the phone into **BootROM** (power off, hold both volume buttons + plug USB, keep holding).
3. Stop `ModemManager`.
4. Run the unlock procedure from the guide (link in section 1) — the tool loads FDL1/FDL2 and
   executes the payload that clears the OEM lock.

After unlocking, verify in Android:

```bash
adb shell getprop ro.boot.flash.locked        # 0
adb shell getprop ro.boot.verifiedbootstate   # orange
```

> ⚠️ Unlocking **wipes all data** (`userdata`). That is expected.

---

## Part 2. Partition backup

Before any modification, save the critical partitions through download mode. Example `spd_dump`
command line (addresses for this chip):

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

Save at least: **`boot_a` (all 64 MiB!)**, `misc`, `splloader`, `uboot`, `pgpt`.

> `FDL2: incompatible partition` in the log is normal, not an error.

---

## Part 3. Patching `boot` with Magisk

Patch the **40-MiB stock `boot_a`** (boot content without the vbmeta area). It is convenient to do
this on the host, without running the app on the phone.

1. Unpack the patch kit: `magiskboot` (x86_64), arm64 `magiskinit`/`magisk`/`init-ld`/`busybox`,
   `stub.apk`, `boot_patch.sh`.
2. Run:

```bash
BOOTMODE=false OUTFD=1 KEEPVERITY=false bash boot_patch.sh boot_a.img
# result: new-boot.img
```

3. Verify the result:
   - the `kernel` is identical to stock;
   - `.backup/init.xz` unpacks to the same stock `init`;
   - Magisk binaries in the ramdisk are arm64.

> ⚠️ At this point `new-boot.img` is **not flashable yet**: it has no vbmeta and no footer.
> You need Part 4.

---

## Part 4. Building the correct 64-MiB image

Take the full stock `boot_a_full.img` (64 MiB, with vbmeta and footer) and "overlay" the patched
boot, restoring the OEM vbmeta and the footer:

```python
# build_image.py
import struct

full  = bytearray(open('boot_a_full.img','rb').read())   # 64 MiB stock
patch = open('new-boot.img','rb').read()                 # patched boot (40 MiB)
stock = open('boot_a.img','rb').read()                   # stock boot (40 MiB)

# 1) write the patched boot at the start of the partition
full[:len(patch)] = patch

# 2) read the AVB footer at the end of the partition
off = len(full) - 64
assert bytes(full[off:off+4]) == b'AVBf', 'no AVBf footer'
orig, vb_off, vb_sz = struct.unpack_from('>QQQ', full, off + 12)

# 3) restore the stock OEM vbmeta
full[vb_off:vb_off+vb_sz] = stock[vb_off:vb_off+vb_sz]

open('magisk_full64.img','wb').write(full)               # ready image
print('ok, vbmeta @', hex(vb_off), 'size', hex(vb_sz), 'footer @', hex(off))
```

Expected values (our case): `vbmeta_offset = 0x266c000`, `vbmeta_size = 0x900`,
`footer @ 0x3ffffc0`.

Post-build checks:

```python
full[vb_off:vb_off+4] == b'AVB0'        # vbmeta in place
full[off:off+4] == b'AVBf'              # footer in place
full[0x1000:0x1000+KLEN] == stock[...]  # kernel identical
```

---

## Part 5. Flashing via fastboot

Flash **`boot_a` only** (not `boot`!) and **only** our full image:

```bash
adb reboot bootloader

# wait for fastboot if needed:
fastboot devices

fastboot flash boot_a magisk_full64.img     # boot_a specifically
fastboot reboot
```

> ⚠️ **NEVER flash `vbmeta` or `vbmeta_*` on this device** — it panics/hangs.
> Flashing `boot_a` only is mandatory, otherwise you get `Write img fail!`.

After boot:

```bash
adb shell getprop sys.boot_completed          # 1
adb shell su -c id                            # uid=0(root) context=u:r:magisk:s0
```

---

## Part 6. Magisk app

Install the **Magisk 30.7 app** (the app version must match the daemon version):

```bash
adb install -r Magisk-v30.7.apk
```

- The 31.x app shows "Requires additional setup" and gives no `su` — **do not install 31.x**.
- On the first `su`, grant "Allow forever".

> ⚠️ Do not use "Uninstall Magisk → Restore images" in the app: it restores only the 40-MiB boot
> without vbmeta/footer → bootloop again. Use Part 7 to roll back.

---

## Part 7. Stock restore from BootROM

If something went wrong:

1. Power the phone off completely.
2. Hold **both** volume buttons and plug in USB (keep holding).
3. Wait for `1782:4d00` (`bcdDevice 2.02`); `ModemManager` is already stopped.
4. Run the restore:

```bash
# stock boot_a (40 MiB)
./restore_boot.sh

# or the full 64 MiB (with vbmeta and footer)
./restore_boot.sh /path/to/boot_a_full.img
```

The `restore_boot.sh` script:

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

Success looks like: `Write Part Done: boot_a, target: 0x2700000, written: 0x2700000` followed by
`reset`.

---

## Part 8. Termux: install and setup

### 8.1 Install

Use the official APK (not the Play Store build):

```bash
# official termux-app arm64 release
adb install -r termux-app_v0.118.3+github-debug_arm64-v8a.apk
```

Verify SHA-256 against the `...sha256sums` file from the release.

### 8.2 Storage access

```bash
adb shell pm grant com.termux android.permission.READ_EXTERNAL_STORAGE
adb shell pm grant com.termux android.permission.WRITE_EXTERNAL_STORAGE
```

Inside Termux the usual links exist (equivalent to `termux-setup-storage`):

```
~/storage/shared -> /storage/emulated/0
~/storage/downloads, dcim, pictures, music, movies, documents
```

### 8.3 Packages

Inside Termux:

```bash
pkg update && pkg upgrade -y
pkg install -y git python nano openssh
pkg install -y root-repo
pkg install -y tsu
```

Verified: `git` 2.56.1, `python` 3.14.10, `nano` 9.3, `openssh` 10.6p2.

> If the phone has no internet, you can temporarily tunnel the host's connection via
> reverse-tethering: `adb reverse tcp:8080 tcp:8080` + an HTTP/HTTPS proxy on the host, and in
> Termux `export http_proxy=http://127.0.0.1:8080 https_proxy=http://127.0.0.1:8080`.

---

## Part 9. Root inside Termux (`tsu`)

`tsu` gives a root shell inside Termux (run `tsu`, exit with `exit`).

**Device-specific quirk:** Magisk keeps `su` in `/system_ext/bin/su`, while `tsu` searches only
`/system/bin/su` and `/system/xbin/su`. Add the path:

```bash
# (root) add /system_ext/bin/su to tsu's search list
su -c 'cp -f /data/data/com.termux/files/usr/bin/tsu{,.bak}'
su -c "sed -i 's#(\"/system/xbin/su\" \"/system/bin/su\")#(\"/system/xbin/su\" \"/system/bin/su\" \"/system_ext/bin/su\")#' \
       /data/data/com.termux/files/usr/bin/tsu"
```

Or just add a symlink:

```bash
su -c 'ln -sf /system_ext/bin/su /data/data/com.termux/files/usr/bin/su'
```

Grant the Termux UID in Magisk (Superuser → "Allow forever"), or in advance:

```bash
su -c 'magisk --sqlite "INSERT OR REPLACE INTO policies VALUES (10186,2,0,1,1);"'
# 10186 is com.termux's UID (check: adb shell dumpsys package com.termux | grep userId)
```

Verify:

```bash
printf 'id\nexit\n' | tsu     # uid=0(root) ... context=u:r:magisk:s0
```

> After a `tsu` package update the `SU_BINARY_SEARCH` edit has to be repeated.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Endless reboot after flashing | Image without OEM vbmeta/footer. Build the full 64-MiB image (Part 4). |
| `Write img fail!` / `fastboot flash boot` | Flash `boot_a`, not `boot`. |
| `fastboot devices` empty | Wait for `18d1:4ee0`, reboot into bootloader again. |
| BootROM not detected (`ff.ff`) | FDL1 is stuck → full power cycle, hold both volume buttons + USB. |
| Download session keeps dropping | Stop `ModemManager`; connect the USB device in VMware. |
| Magisk app asks for "additional setup", `su` fails | App version ≠ daemon version. Install app **30.7**. |
| `tsu`: "No superuser binary detected" | `su` lives in `/system_ext/bin/su` — fix `SU_BINARY_SEARCH` (Part 9). |
| `pkg`/`python3` not found in Termux after `run-as` | Needs a proper env (`PREFIX`, `PATH`, `LD_LIBRARY_PATH`) — inside the app itself it works. |

---

## Appendix: addresses and command cheat sheet

**Addresses for `spd_dump`:**
- FDL1: `0x65000800`
- FDL2: `0x9efffe00`
- exec_addr: `0x65015f08`
- `blk_size` for FDL2: `0x800` (load), `0xf800` (read/write)

**AVB `boot_a`:**
- `original_image_size = 0x266c000` (40 288 256)
- `vbmeta_offset = 0x266c000`, `vbmeta_size = 0x900`
- footer `AVBf` @ `0x3ffffc0`

**Quick flashing:**

```bash
adb reboot bootloader
fastboot flash boot_a magisk_full64.img
fastboot reboot
```

**Root check:**

```bash
adb shell su -c 'id; magisk -v'
```

---

## 16. Partition layout (GPT)

Taken from a working device (`pgpt` dump), sizes in MiB. A/B layout, active slot `a`.

| Partition | MiB | Purpose |
|---|---|---|
| `splloader` | 0.25 | primary bootloader (not visible in GPT, dumped separately) |
| `uboot_a` / `uboot_b` | 3 / 3 | U-Boot |
| `boot_a` / `boot_b` | **64 / 64** | root target (AVB hash-footer, see Part 2) |
| `init_boot_a` / `init_boot_b` | 8 / 8 | zeroed on this device — **do not use for root** |
| `vendor_boot_a` / `vendor_boot_b` | 100 / 100 | |
| `dtb_a` / `dtb_b` | 8 / 8 | |
| `dtbo_a` / `dtbo_b` | 8 / 8 | |
| `super` | 4900 | dynamic partitions: `system`, `vendor`, `product`, `system_ext`, `odm` |
| `vbmeta_a` / `vbmeta_b` | 1 / 1 | **do not flash** |
| `vbmeta_system_*`, `vbmeta_vendor_*`, `vbmeta_product_*`, `vbmeta_odm_*`, `vbmeta_system_ext_*` | 1 | **do not flash** |
| `misc` | 1 | boot flags / wipe |
| `metadata` | 64 | |
| `cache` | 64 | |
| `persist` | 2 | calibration |
| `userdata` | the rest | user data (wiped on unlock) |

<details>
<summary>Full table (76 partitions)</summary>

```
prodnv 64 · miscdata 1 · misc 1
trustos_a 6 · trustos_b 6 · sml_a 1 · sml_b 1
uboot_a 3 · uboot_b 3 · uboot_log 16
logo 8 · fbootlogo 8
l_fixnv1_a 2 · l_fixnv2_a 2 · l_fixnv1_b 2 · l_fixnv2_b 2
l_runtimenv1 2 · l_runtimenv2 2 · persist 2
l_modem_a 25 · l_modem_b 25 · l_deltanv_a 1 · l_deltanv_b 1
l_gdsp_a 10 · l_gdsp_b 10 · l_ldsp_a 20 · l_ldsp_b 20 · l_agdsp_a 6 · l_agdsp_b 6
pm_sys_a 1 · pm_sys_b 1 · teecfg_a 1 · teecfg_b 1
hypervsior_a 10 · hypervsior_b 10
boot_a 64 · boot_b 64 · vendor_boot_a 100 · vendor_boot_b 100
init_boot_a 8 · init_boot_b 8 · dtb_a 8 · dtb_b 8 · dtbo_a 8 · dtbo_b 8
super 4900 · cache 64 · blackbox 500
vbmeta_a 1 · vbmeta_b 1 · metadata 64 · sysdumpdb 10
vbmeta_system_a 1 · vbmeta_system_b 1 · vbmeta_vendor_a 1 · vbmeta_vendor_b 1
vbmeta_system_ext_a 1 · vbmeta_system_ext_b 1
vbmeta_product_a 1 · vbmeta_product_b 1 · vbmeta_odm_a 1 · vbmeta_odm_b 1
avbmeta_rs_a 1 · avbmeta_rs_b 1
common_rs1_a 8 · common_rs1_b 8 · common_rs2_a 16 · common_rs2_b 16
calinv 2 · tranfs 300 · tkv_a 1 · tkv_b 1
userdata 0xffffffff (the rest)
```

</details>

---

## 17. Checklist

### Before you start

- [ ] Phone charge at least 50 %, original cable.
- [ ] Data backed up: **unlocking wipes `userdata`**.
- [ ] `adb`, `fastboot`, `python3` installed.
- [ ] `spd_dump`, `fdl1-dl.bin` and `fdl2-dl.bin` for UMS9230 at hand.
- [ ] **Magisk 30.7** (APK) and the `magiskboot` + arm64 binaries for host-side patching.
- [ ] USB passed through in VMware: *VM → Removable Devices → TECNO → Connect*.
- [ ] `ModemManager` stopped: `sudo systemctl stop ModemManager ModemManager.service`.

### After each stage

| Stage | Check | Expected |
|---|---|---|
| Unlock | `adb shell getprop ro.boot.flash.locked` | `0` |
| | `adb shell getprop ro.boot.verifiedbootstate` | `orange` |
| `boot_a` dump | size of `boot_a_full.img` | exactly `67 108 864` bytes (64 MiB) |
| Magisk patch | `kernel` in `new-boot.img` vs stock | identical |
| Image build | `AVB0` at `0x266c000`, `AVBf` at `0x3ffffc0` | in place |
| Flashing | `spd_dump`/`fastboot` output | `Write Part Done: boot_a … 0x2700000` |
| Boot | `adb shell getprop sys.boot_completed` | `1` |
| Root | `adb shell su -c id` | `uid=0(root) … u:r:magisk:s0` |
| Termux | `printf 'id\nexit\n' \| tsu` | `uid=0(root)` |

---

## Repository files

| File | Purpose |
|---|---|
| `README.md` | main guide (Russian) |
| `README_EN.md` | this English version |
| `RUNBOOK.md` | step-by-step unlock and root procedure |
| `CHANGELOG.md` | change history |
| `scripts/build_image.py` | builds the correct 64-MiB `boot_a` (OEM vbmeta + AVB footer) |
| `scripts/restore_boot.sh` | restores `boot_a` from BootROM |
| `scripts/flash_fastboot.sh` | flashes `boot_a` via fastboot |
| `scripts/proxy.py` | HTTP/HTTPS proxy for Termux reverse-tethering |
| `scripts/README.md` | how to use the scripts |
| `LICENSE` | MIT |

---

## License

The guide text may be distributed under **CC BY 4.0** or **MIT** (your choice).
Magisk is a separate project (John Wu and the community), see its own license.
