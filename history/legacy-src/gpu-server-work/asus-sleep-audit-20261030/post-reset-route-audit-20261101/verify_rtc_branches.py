"""Exact KC byte checks for the proposed transport boundary; offline only."""
from pathlib import Path
import hashlib
import json
import struct
import uuid

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'capture-channel-audit/late-stage-20261031/AppleRTC-KC-view.macho'
raw = SOURCE.read_bytes()
segments = []
off = 32
image_uuid = None
for _ in range(struct.unpack_from('<I', raw, 16)[0]):
    command, size = struct.unpack_from('<II', raw, off)
    if command == 0x19:
        va, _, fileoff, filesize = struct.unpack_from('<QQQQ', raw, off + 24)
        segments.append((va, fileoff, filesize))
    if command == 0x1b:
        image_uuid = str(uuid.UUID(bytes=raw[off + 8:off + 24])).upper()
    off += size
assert image_uuid == '0774141D-5C4D-3358-9664-E597F882147A'


def read(address, count):
    for va, fileoff, filesize in segments:
        if va <= address and address + count <= va + filesize:
            return raw[fileoff + address - va:fileoff + address - va + count]
    raise ValueError(hex(address))


checks = []


def exact(address, value, meaning):
    expected = bytes.fromhex(value)
    assert read(address, len(expected)) == expected
    checks.append({'address': hex(address), 'bytes': expected.hex(), 'meaning': meaning})


def relative(address, opcode, target, meaning):
    data = read(address, 5)
    assert data[0] == opcode and address + 5 + struct.unpack_from('<i', data, 1)[0] == target
    checks.append({'address': hex(address), 'bytes': data.hex(), 'target': hex(target), 'meaning': meaning})


exact(0xffffff8001c20ebb, '89cb', 'save phase from ecx to ebx')
exact(0xffffff8001c20ebd, '8955cc8975c8', 'save b and a as separate 32-bit arguments')
exact(0xffffff8001c20f52, '85db8955d08975d47440', 'phase zero branches to full-word path')
exact(0xffffff8001c20f81, 'beb7000000', 'nonzero phase path selects B7')
relative(0xffffff8001c20f97, 0xe9, 0xffffff8001c210a7, 'nonzero phase skips full-word stores')
for address, reg in [(0xffffff8001c20fc5,0xb0),(0xffffff8001c20fe1,0xb1),
                     (0xffffff8001c20ff7,0xb2),(0xffffff8001c21007,0xb3),
                     (0xffffff8001c2104a,0xb4),(0xffffff8001c21066,0xb5),
                     (0xffffff8001c2107c,0xb6),(0xffffff8001c21090,0xb7)]:
    exact(address, (b'\xbe' + struct.pack('<I', reg)).hex(), 'full-word register selector')
relative(0xffffff8001c2117d, 0xe8, 0xffffff80004ca920, 'IOSimpleLockUnlock before function end')
relative(0xffffff8001c21185, 0xe8, 0xffffff80004cd010, 'restore prior interrupt-enable state before function end')
exact(0xffffff8001c2118a, '4585ff0f94c008d87508', 'conditional updateChecksum remains after unlock')
exact(0xffffff8001c2129d, '4883c4385b415c415d415e415f5dc3', 'common epilogue; final RET at 1c212ab')
exact(0xffffff8001c23861, '31f631d2b91f000000', 'setAlarmEnable passes a=0,b=0,phase=1F')
relative(0xffffff8001c2386a, 0xe8, 0xffffff8001c20eaa, 'known native call and return PC 1c2386f')
result = {'source': str(SOURCE), 'source_sha256': hashlib.sha256(raw).hexdigest(),
          'module_uuid': image_uuid, 'checks': checks, 'check_count': len(checks),
          'conclusion': 'Attaching a/b data while retaining phase=31 does not write that data. A diagnostic word requires phase=0 or a separate qualified call. A post-return marker must follow the complete native RET, not merely the B7 store or unlock.',
          'late_added_RTC_call_qualified': False, 'candidate_built': False,
          'physical_writes': [], 'power_actions': []}
(ROOT / 'rtc-native-branch-verification.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'native_uuid': image_uuid, 'exact_byte_checks_passed': len(checks), 'late_added_call_qualified': False}))
