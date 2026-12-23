"""Reproduce comparisons of already exported tables. No IOKit or hardware access."""
from pathlib import Path
import hashlib
import json
import plistlib
import struct

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT.parent
LINUX = Path('/Users/a123456/Downloads/ASUS-LinuxSleep-20261028-023939Z')
LIVE = ROOT / 'live-acpi'
CONFIG = AUDIT / 'stage-journal-v3/backup/EFI/OC/config.plist'
config = plistlib.loads(CONFIG.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def transformed(data):
    # A byte comparison operation, not an emulation of OpenCore's patch engine.
    for patch in config['ACPI']['Patch']:
        if patch['Enabled']:
            data = data.replace(patch['Find'], patch['Replace'])
    data = bytearray(data)
    data[9] = 0
    data[9] = (-sum(data)) & 255
    return bytes(data)


live = {f.name: f.read_bytes() for f in LIVE.glob('*.aml')}
assert len(live) == 45
for name, data in live.items():
    assert len(data) == struct.unpack_from('<I', data, 4)[0], name
    if name != 'FACS.aml':
        assert sum(data) % 256 == 0, name
dsdt = (LINUX / 'acpi/DSDT.aml').read_bytes()
assert transformed(dsdt) == live['DSDT.aml']
assert (LINUX / 'acpi/FACP.aml').read_bytes() == live['FACP.aml']
native = []
for path in sorted((LINUX / 'acpi').glob('SSDT*.aml')):
    data = transformed(path.read_bytes())
    matches = [name for name, other in live.items() if name.startswith('SSDT') and other == data]
    assert len(matches) == 1, path
    native.append({'linux_name': path.name, 'linux_sha256': sha(path.read_bytes()), 'live_name': matches[0]})
assert len(native) == 14
added = []
for entry in config['ACPI']['Add']:
    if not entry['Enabled']:
        continue
    data = (AUDIT / 'stage-journal-v3/backup/EFI/OC/ACPI' / entry['Path']).read_bytes()
    matches = [name for name, other in live.items() if name.startswith('SSDT') and other == data]
    assert len(matches) == 1, entry
    added.append({'config_path': entry['Path'], 'sha256': sha(data), 'live_name': matches[0]})
assert len(added) == 11
assert len({row['live_name'] for row in native + added}) == 25
fadt = live['FACP.aml']
flags = struct.unpack_from('<I', fadt, 112)[0]
result = {
    'live_table_count': len(live), 'all_lengths_and_applicable_checksums_valid': True,
    'linux_success_fadt_identical_to_live': True,
    'linux_dsdt_plus_three_byte_replacements_and_checksum_identical_to_live': True,
    'native_ssdt_matches': native, 'configured_overlay_matches': added,
    'fadt': {'flags': hex(flags), 'hardware_reduced': bool(flags & (1 << 20)),
             'low_power_s0_capable': bool(flags & (1 << 21)),
             'pm1a_control': hex(struct.unpack_from('<I', fadt, 64)[0]),
             'pm1b_control': hex(struct.unpack_from('<I', fadt, 68)[0]),
             'day_alarm': fadt[106], 'month_alarm': fadt[107], 'century': fadt[108]},
    'source_manifest': {name: sha(data) for name, data in sorted(live.items())},
    'scope': 'Current exported AML bytes accounted for. Does not execute AML, read live GNVS fields, prove identical runtime method paths, or reveal final macOS sleep callback state.',
    'power_actions': [], 'physical_writes': []
}
(ROOT / 'table-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'verified': True, 'tables': len(live), 'native_ssdt': len(native), 'overlays': len(added), 'fadt': result['fadt']}))
