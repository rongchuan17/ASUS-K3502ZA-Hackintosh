# ft9366-rek

Reverse engineering the FocalTech **FT9366** fingerprint sensor behind a Realtek
**RTS5811** USB bridge (`2808:a658`), found in ASUS VivoBook laptops (tested on a
K3502ZA, Fedora 44).

> `rek`: what the vendor driver logs every time its finger-detect baseline goes
> bad (`wrong bae ,rek`) and it re-calibrates.

Two tracks:

1. **Vendor driver on a modern distro**: install scripts and fixes for
   FocalTech's closed `libfprint` build. Works today.
2. **Open driver**: a native libfprint driver written from scratch from USB
   captures, in [V8V88V8V88/libfprint, branch `ft9366`](https://github.com/V8V88V8V88/libfprint/tree/ft9366).
   The hardware side works; matching is **not** reliable yet.

## Status

| | Vendor driver | Open driver |
|---|---|---|
| Sensor init, finger down/up, image capture | ✅ | ✅ |
| Enroll | ✅ | ✅ |
| Verify / login / sudo | ✅ | ❌ matching not reliable, **do not use for auth** |
| Finger resting on sensor at login (GDM) | ⚠️ breaks detection | ✅ fixed |
| Works with current libfprint | ❌ frozen at 1.94.4 | ✅ |

## 1. Vendor driver on Fedora

FocalTech shipped a whole libfprint 1.94.4 with their closed driver compiled in.
libfprint has no driver plugin ABI, so the build is frozen there. fprintd 1.94.x
still loads it because the soname (`libfprint-2.so.2`) is unchanged.

There are two builds of it around:

| Build | libgusb imports | On libgusb 0.4.x |
|---|---|---|
| Ubuntu 22.04 `.deb` | 6 symbols at `LIBGUSB_0.1.0` that 0.4.x no longer exports | needs [leopalladium's shim](https://github.com/leopalladium/focaltech-ft9366-arch-shim) |
| FocalTech's Fedora `.rpm` (`1.94.4+tod1`, 2024-06-27) | same symbols at `LIBGUSB_0.2.8` | loads as is, no shim |

The original FocalTech repository was taken down (DMCA, Oct 2025), so the binary
is **not** included here. The Fedora RPM is in
[vladejj/Debian-and-Fedora-fingerprin-setup-for-a658-sensor](https://github.com/vladejj/Debian-and-Fedora-fingerprin-setup-for-a658-sensor).
Extract `usr/lib64/libfprint-2.so.2.0.0` from it into `blob/fedora-rpm/`; sha256
`370abbfd3f052f913f9633ea9422e3ef193ba0937a33617fc5db0af8f43c180c`.

```sh
sudo scripts/install.sh && fprintd-enroll   # swap libfprint, versionlock, udev fix
sudo scripts/gdm-fix.sh                     # optional: more tries at the GDM prompt
sudo scripts/uninstall.sh                   # back to stock Fedora libfprint
```

Fixes over the common guides:

- **Backup outside `/usr/lib64`.** A backup such as `libfprint-2.so.2.0.0.bak`
  next to the library has the same SONAME; `ldconfig` then points
  `libfprint-2.so.2` back at the stock library and the sensor is "not found".
- **`dnf versionlock`**, so an update doesn't silently swap the library back.
- **USB autosuspend off** through a udev rule that also applies on `change`.
- **GDM**: an authselect profile gives `pam_fprintd` 10 tries / 60 s at the login
  screen only (sudo unchanged).

Known vendor bug: every device open resets and re-calibrates the sensor. If a
finger rests on it at that moment, the finger-detect baseline is wrong for the
whole session: the chip floods `INT 0x10 (inv)` and never reports a touch until
its watchdog logs `wrong bae ,rek`. This is why fingerprint login at GDM fails
so often. Workaround: wait 1-2 s after the prompt, lift the finger between tries.

Also: a GDM fingerprint login can't unlock GNOME Keyring (there is no password to
unlock it with). Log in with the password once per boot, or give the keyring an
empty password if the disk is encrypted.

## 2. Open driver

Wire protocol, registers and interrupts: [`re/PROTOCOL.md`](re/PROTOCOL.md).
The short version:

- bulk OUT `0x01` / IN `0x82`; opcode + `~opcode` + big-endian fields
- `04`/`05` read/write 16-bit registers, `08`/`09` 8-bit, `06` burst read
- frame: `06 f9 9a05 1400` → 64×80 px, 16-bit
- finger detect: 4-zone baseline in `0x80b0`, IRQ via `9a8b == 0x9362`, reason in `9a82`

What the driver does beyond the vendor one:

- keeps a good baseline across activations and re-checks it every ~2 s while
  idle, so a baseline taken with a finger on the sensor heals itself
- confirms finger-up with a manual measurement
- finds dead pixels per unit from the background frame
- resets the USB device on open (the bridge wedges if a client dies mid-transfer)

### Matching: why it isn't done

The sensor sees ~3×4 mm of the finger. Measured on labelled data (genuine =
enrolled finger, impostor = two other fingers):

| Method | Result |
|---|---|
| libfprint NBIS (minutiae) | score 0 even for the enrolled finger: too few minutiae |
| Whole-image NCC | other fingers up to 0.75, genuine 0.53-0.62 |
| Band-limited phase-only correlation | no separation |
| Minutiae after NCC alignment | sweat pores create false minutiae |
| Harris keypoints + ratio test + RANSAC (current) | clear when touches overlap (7-33 vs ≤5), but natural touches often don't overlap the enrolled patches enough |

The periodic ridges of any finger line up somewhere, so whole-image methods get
fooled. Next steps: stitch enroll touches into a mosaic, orientation-aware
descriptors, or a small learned matcher.

### Tools

```
re/PROTOCOL.md        protocol notes
re/ft9366_decode.py   usbmon capture -> readable command trace, frame dump
re/prep.c             raw frame + background -> matcher input, several variants
re/matchlab.c         whole-image matchers (NCC, block NCC, POC, minutiae)
re/kpmatch.c          keypoint matcher lab
scripts/capture*.sh   record usbmon traffic + the vendor driver's debug log together
scripts/dev-access.sh let your user open the sensor to test a libfprint build
logs/                 journal excerpts of the vendor driver's bug
```

The driver writes processed and raw frames when `FT9366_DUMP=dir` is set, so
datasets can be collected and matchers compared offline. No fingerprint data is
published here.

## Legal

The vendor driver is FocalTech's proprietary code and is not redistributed here.
The open driver is written from USB captures and the vendor driver's own debug
output, for interoperability. It contains none of the vendor code.
