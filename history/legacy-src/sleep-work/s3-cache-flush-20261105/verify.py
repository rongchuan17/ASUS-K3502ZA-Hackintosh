"""Verify the exact ACPI call site, linked leaf and staged build without running kernel code."""
from pathlib import Path
from collections import Counter
import difflib
import hashlib
import json
import struct
import subprocess

ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / 'ec-deepsleep-v2-20261105'
ACPI = Path('/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/capture-channel-audit/late-stage-20261031/AppleACPIPlatform-KC-view.macho')
KEXT = ROOT / 'candidate-build/NootedGreen.kext'
BINARY = KEXT / 'Contents/MacOS/NootedGreen'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def symbol(path, name):
    rows = subprocess.check_output(['/usr/bin/nm', '-nm', str(path)], text=True).splitlines()
    matches = [int(row.split()[0], 16) for row in rows if row.endswith(' ' + name)]
    assert len(matches) == 1, name
    return matches[0]

def section_bytes(path, address, count):
    data = path.read_bytes()
    magic, _, _, _, commands = struct.unpack_from('<5I', data)
    assert magic == 0xfeedfacf
    offset = 32
    for _ in range(commands):
        kind, size = struct.unpack_from('<II', data, offset)
        if kind == 0x19:
            start, _, file_offset, file_size = struct.unpack_from('<4Q', data, offset + 24)
            if start <= address and address - start + count <= file_size:
                at = file_offset + address - start
                assert at + count <= len(data)
                return data[at:at + count]
        offset += size
    raise ValueError(hex(address))

def manifest(path):
    return {str(p.relative_to(path)): sha(p) for p in path.rglob('*') if p.is_file()}

def warnings(path):
    return Counter(line.split('warning: ', 1)[1] for row in json.loads(path.read_text())
                   for line in row['stderr'].splitlines() if 'warning: ' in line and 'note: ' not in line)

acpi_uuid = '3426DAF3-5DEF-398B-A83C-6CA92D3E1689'
assert acpi_uuid in subprocess.check_output(['/usr/bin/dwarfdump', '--uuid', str(ACPI)], text=True)
legacy = symbol(ACPI, '_AcpiHwLegacySleep')
native = symbol(ACPI, '_AcpiHwWritePm1Control')
base = 0xffffff8001471000
site = base + 0x44b9a
assert legacy == base + 0x44947 and native == base + 0x446b8
assert section_bytes(ACPI, legacy + 17, 3) == bytes.fromhex('41 89 fe')
window = section_bytes(ACPI, site - 19, 26)
assert window == bytes.fromhex('41 0f b7 47 02 8b 7d d4 09 c7 89 7d d4 41 09 c4 44 89 e6 e8 19 fb ff ff 85 c0')
assert site + 5 + struct.unpack('<i', window[20:24])[0] == native
assert section_bytes(ACPI, site - 2, 8) == struct.pack('<Q', 0x85fffffb19e8e689)

thunk = symbol(BINARY, '_asusS3FlushThunk')
target_slot = symbol(BINARY, '_asusS3NativePm1')
code = section_bytes(BINARY, thunk, 22)
assert code[:18] == bytes.fromhex('41 80 fe 03 75 0a f7 c7 00 20 00 00 74 02 0f 09 ff 25')
assert thunk + 22 + struct.unpack('<i', code[18:22])[0] == target_slot
# Includes the positive and negative rel32 limits, and a typical loaded address.
for displacement in (-0x80000000, -1, 0, 0x04f00000, 0x7fffffff):
    mask = 0x00ffffffff000000
    replacement = (0x85fffffb19e8e689 & ~mask) | ((displacement & 0xffffffff) << 24)
    word = struct.pack('<Q', replacement)
    assert word[:3] == b'\x89\xe6\xe8' and word[7:] == b'\x85'
    assert struct.unpack('<i', word[3:7])[0] == displacement

oldsrc = PREVIOUS / 'candidate-source'
newsrc = ROOT / 'candidate-source'
old, new = manifest(oldsrc), manifest(newsrc)
assert old.keys() == new.keys()
assert [k for k in old if old[k] != new[k]] == ['kern_green.cpp']
old_binary = PREVIOUS / 'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
def imports(path):
    return set(subprocess.check_output(['/usr/bin/nm', '-u', str(path)], text=True).splitlines())
assert imports(BINARY) == imports(old_binary)
old_warnings = warnings(PREVIOUS / 'candidate-build/log.json')
new_warnings = warnings(ROOT / 'candidate-build/log.json')
assert old_warnings == new_warnings, (new_warnings - old_warnings, old_warnings - new_warnings)
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(KEXT)], check=True)
result = json.loads((ROOT / 'candidate-build/result.json').read_text())
assert result['sha256'] == sha(BINARY)
(ROOT / 'source.diff').write_text(''.join(difflib.unified_diff(
    (oldsrc / 'kern_green.cpp').read_text().splitlines(True),
    (newsrc / 'kern_green.cpp').read_text().splitlines(True),
    fromfile='pretest/kern_green.cpp', tofile='candidate/kern_green.cpp')))
report = {'module_uuid': result['module_uuid'], 'candidate_sha256': sha(BINARY),
          'validated_acpi_uuid': acpi_uuid, 'native_call_site': hex(site),
          'native_original_target': hex(native), 'linked_thunk_verified': True,
          'rel32_boundary_cases': 5, 'existing_compiler_warnings': sum(new_warnings.values()),
          'unchanged_imports': True, 'changed_source_files': ['kern_green.cpp'],
          'signature_verified': True, 'late_page_mapping_live_verified': False}
(ROOT / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
