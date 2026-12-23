"""Offline validation of this failed capture; no system, USB or physical-memory access."""
from pathlib import Path
import hashlib
import json
import struct
import uuid
import zlib

ROOT = Path(__file__).resolve().parent
STARTUP = ROOT.parent / 'startup'
receipt = json.loads((STARTUP / 'receipt.json').read_text())
input_name = 'ASUS-SJ3-2fa68ad1f14c-INPUT.bin'
report_name = 'ASUS-SJ3-2fa68ad1f14c-READ.bin'
inp = (ROOT / input_name).read_bytes()
raw = (ROOT / report_name).read_bytes()


def committed(data):
    crc, commit = struct.unpack_from('<II', data, len(data) - 8)
    return crc == zlib.crc32(data[:-8]) and commit == (crc ^ 0xffffffff)


assert len(inp) == 144 and inp == (STARTUP / input_name).read_bytes()
assert hashlib.sha256(inp).hexdigest() == receipt['input_sha256']
assert committed(inp[:64]) and committed(inp[64:])
assert inp[:8] == b'ASJSD003' and inp[64:72] == b'ASJRN003'
case = uuid.UUID(receipt['case_uuid']).bytes
assert inp[16:32] == case
identities = tuple(uuid.UUID(receipt[key]).bytes for key in ('case_uuid', 'boot_uuid', 'generation_uuid'))
assert tuple(inp[start:start + 16] for start in (80, 96, 112)) == identities
address = struct.unpack_from('<Q', inp, 32)[0]
assert 0x1000000 <= address <= 0x100000000 - 4096 and address % 4096 == 0
assert struct.unpack_from('<I', inp, 48)[0] == zlib.crc32(inp[64:])
assert len(raw) == 4344 and committed(raw)
assert raw[:8] == b'ASJSRD03' and struct.unpack_from('<II', raw, 8) == (3, 4344)
assert raw[16:32] == case and raw[32:176] == inp
outcome, flags, map_status, allocation_status, free_status, allocated, gate, bad, crc, memory_type, attrs = struct.unpack_from('<II4Q4IQ', raw, 176)
assert outcome == 6 and flags == 11
assert map_status == allocation_status == free_status == gate == 0 and allocated == address
assert memory_type == 7 and attrs & 8 and not attrs & (0x8000000000000000 | 0x2000 | 0x20000)
page = raw[240:4336]
assert len(page) == 4096 and zlib.crc32(page) == crc
differences = [i for i in range(80) if page[i] != inp[64 + i]]
assert differences and bad == differences[0]
valid_slots = []
for slot in range(50):
    block = page[80 + slot * 80:160 + slot * 80]
    if committed(block) and tuple(block[start:start + 16] for start in (0, 16, 32)) == identities:
        valid_slots.append(slot + 1)
result = {
    'report_sha256': hashlib.sha256(raw).hexdigest(),
    'input_sha256': hashlib.sha256(inp).hexdigest(),
    'report_bytes': len(raw), 'report_crc_and_commit_valid': True,
    'external_input_and_case_boot_generation_binding_valid': True,
    'outcome': outcome, 'outcome_name': 'captured_page_immutable_identity_mismatch',
    'flags': flags, 'map_claim_postclaim_gate_release_succeeded': True,
    'physical_address': hex(address), 'page_crc_valid': True,
    'page_sha256': hashlib.sha256(page).hexdigest(),
    'first_bad_header_byte': bad, 'header_matching_bytes': 80 - len(differences),
    'nonzero_page_bytes': sum(byte != 0 for byte in page),
    'expected_header_present': inp[64:] in page,
    'identity_occurrences': {key: page.count(value) for key, value in zip(('case_uuid', 'boot_uuid', 'generation_uuid'), identities)},
    'valid_expected_identity_record_slots': valid_slots,
    'qualified_event_count': 0,
    'conclusion': 'This read did not recover an identifiable journal. It does not locate the sleep failure or establish whether any stage was executed.',
    'not_established': ['exact time contents changed', 'firmware overwrite versus another cause', 'memory encryption or reset-key change', 'last executed sleep stage', 'late hook execution correctness'],
    'physical_memory_scans': [], 'physical_writes': [], 'power_actions': []
}
(ROOT / 'independent-report-audit.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
