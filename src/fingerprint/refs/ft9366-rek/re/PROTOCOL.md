# RTS5811 / FT9366 wire protocol (work in progress)

Everything here comes from `usbmon` captures in `captures/` lined up against the
blob's own debug log (`*.blob.log`). Decoder: `re/ft9366_decode.py`.

## Transport

- USB `2808:a658`, bulk **EP 0x01 OUT** (commands) and **EP 0x82 IN** (replies).
- Command byte 0 = opcode, byte 1 = `~opcode` (check byte). Multi-byte fields are big-endian.

| Op | Bytes | Meaning (confidence) | Reply |
|----|-------|---------------------|-------|
| `04` | `04 fb AAAA NNNN` | read N × u16 from reg AAAA (high) | 2N bytes |
| `05` | `05 fa AAAA NNNN VVVV…` | write N × u16 to reg AAAA (high) | – |
| `06` | `06 f9 AAAA NNNN` | burst read N × u16, used for image (high) | 2N bytes |
| `08` | `08 f7 RR 00 00` | read 8-bit reg RR (high) | 1 byte |
| `09` | `09 f6 RR VV` | write 8-bit reg RR (high) | – |
| `5a` / `a5` | `5a a5 00` / `a5 5a 00` | bracket around 8-bit reg access; CS on/off or bank switch? (low) | – |
| `c0` `c2` `c4` | `c0 3f 00` … | one-byte sensor commands; `c4` right before image read (low) | – |
| `4c` | `4c 5a 01 00` | bridge status / hello (low) | `04 00 00 04` |

## Image

- `06 f9 9a05 1400` → 0x1400 u16 = 10240 bytes = **64 × 80 px, 16-bit BE**.
- 3 empty frames at init (DAC calibration / background), then one per touch.
- Subtracting an empty frame gives clean ridges (`captures/02-finger-clean.png`).

## Registers seen

| Reg | Use (guess) | Evidence |
|-----|-------------|----------|
| `9a8b` | IRQ / status poll, 0 = idle | ~4000 reads per capture; value `9362` seen too (chip id?) |
| `80b0` ×4 | **FDT finger-detect baseline, 4 zones** | written values = blob log `fw9366_fdt_base_Min_Updata Base[4]` exactly |
| `9a84` | mode / FDT control | written around every detect-mode switch |
| `9801`–`980d`, `9881`–`9887` | AFE / DAC setup | written during `fw9366_init_chip` |
| `r80` (8-bit) | status byte (`50`, `52`, `54` …) | read inside `5a`/`a5` brackets |

## Finger-detect bug

Blob computes the `80b0` baseline once per device open. Finger down = sample
drops more than `FDT_DELT_DOWN_LO = 50` below baseline, up = within 45. A baseline
taken with a finger present is wrong for the whole session → chip reports
`INT 0x10 (inv)` and never `0x2 (down)` until the watchdog re-inits (`wrong bae ,rek`).
An open driver can fix this by re-sampling `80b0` whenever the finger lifts.

## Matcher

`captures/03-verify-bad` (other finger) matched on the first try, but the open
driver later produced the same dotted-looking pattern from the enrolled right
index finger, so that image may well be the same finger. Not evidence of a false
accept; needs a controlled test.

## Captures

| # | Scenario | Result |
|---|----------|--------|
| 01 | init, no touch | 3 background frames |
| 02 | verify, enrolled finger | 2 retry, then match; 7 frames |
| 03 | verify, other finger | match (unconfirmed, see Matcher) |
| 04 | finger on sensor during init | 116 abnormality errors, no match |
