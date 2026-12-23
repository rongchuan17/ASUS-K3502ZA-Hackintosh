#!/usr/bin/env bash
# Run from Ubuntu on the ASUS K3502ZA after booting with SOF IPC3 debug enabled.
set -euo pipefail
export LC_ALL=C

if [[ $EUID != 0 ]]; then
    echo 'Run with sudo from Ubuntu or another Linux live system.' >&2
    exit 1
fi

pci=/sys/bus/pci/devices/0000:00:1f.3
if [[ $(<"$pci/vendor") != 0x8086 || $(<"$pci/device") != 0x51c8 ]]; then
    echo 'Expected the Intel 8086:51c8 audio controller at 00:1f.3.' >&2
    exit 1
fi

devices=$(arecord -l)
read -r card pcm < <(sed -nE 's/^card ([0-9]+): sofhdadsp .*device ([0-9]+): DMIC .*/\1 \2/p' <<<"$devices" | head -n 1) || {
    printf '%s\n' "$devices" >&2
    echo 'No SOF digital microphone PCM found. Check the firmware and topology in dmesg.' >&2
    exit 1
}

out=$(mktemp -d "${PWD}/k3502za-dmic-XXXXXXXX")
printf '%s\n' "$devices" > "$out/arecord-l.txt"
cat /proc/cmdline > "$out/cmdline.txt"
cp /sys/firmware/acpi/tables/NHLT "$out/NHLT.bin"
dmesg > "$out/dmesg-before.txt"

echo 'Speak near the laptop during the 6-second test.'
result=0
arecord -D "hw:$card,$pcm" -t raw -f S32_LE -c 2 -r 48000 -d 6 --dump-hw-params \
    2>"$out/arecord.txt" | python3 -c '
import array
import math
import sys

data = array.array("i")
data.frombytes(sys.stdin.buffer.read())
if len(data) < 48000 * 2:
    raise SystemExit("Capture contains less than one second of audio")
for channel in range(2):
    samples = data[channel::2]
    rms = math.sqrt(sum(float(s) * s for s in samples) / len(samples))
    dbfs = f"{20 * math.log10(rms / (1 << 31)):.1f}" if rms else "-inf"
    print(f"Channel {channel + 1}: {len(samples)} frames, RMS {dbfs} dBFS")
' | tee "$out/levels.txt" || result=$?

dmesg > "$out/dmesg-after.txt"
python3 - "$out" <<'PY'
import re
import sys
from pathlib import Path

directory = Path(sys.argv[1])
before = (directory / "dmesg-before.txt").read_text(errors="replace").splitlines()
after = (directory / "dmesg-after.txt").read_text(errors="replace").splitlines()
anchor = re.compile(r"^\[\s*(\d+\.\d+)\]")
timestamp = max(float(m[1]) for line in before if (m := anchor.match(line)))
new = [line for line in after if (m := anchor.match(line)) and float(m[1]) >= timestamp]
(directory / "dmic-ipc.txt").write_text("\n".join(new) + "\n")
if not any("Message payload:" in line for line in new):
    print("SOF IPC payloads missing. Check the IPC3 debug parameters.", file=sys.stderr)
PY
tar -czf "$out.tar.gz" -C "$PWD" "${out##*/}"
printf 'Saved %s.tar.gz\n' "$out"
exit "$result"
