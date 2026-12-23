#!/usr/bin/env python3
"""Read-only, exact Boot KC EC dispatch audit. Never executes target code."""
from pathlib import Path
import hashlib
import json
import struct
import uuid

HERE = Path(__file__).resolve().parent
SOURCE = Path('/System/Library/KernelCollections/BootKernelExtensions.kc')
data = SOURCE.read_bytes()
assert hashlib.sha256(data).hexdigest() == '21d6da1c4c3e7b72dddf5144da8a4c4b48e294249a16018a5006b61bb2155ccc'


def commands(base=0):
    assert struct.unpack_from('<I', data, base)[0] == 0xfeedfacf
    at = base + 32
    for _ in range(struct.unpack_from('<I', data, base + 16)[0]):
        command, size = struct.unpack_from('<II', data, at)
        assert size >= 8 and at + size <= len(data)
        yield command, at, size
        at += size


segments = []
entries = {}
for command, at, size in commands():
    if command == 0x19:
        name = data[at+8:at+24].split(b'\0')[0].decode()
        vm, vmsize, fileoff, filesize = struct.unpack_from('<4Q', data, at+24)
        segments.append((name, vm, vmsize, fileoff, filesize))
    elif command == 0x80000034:
        fixups = struct.unpack_from('<I', data, at+8)[0]
    elif command == 0x80000035:
        vm, fileoff, nameoff = struct.unpack_from('<QQI', data, at+8)
        name = data[at+nameoff:at+size].split(b'\0')[0].decode()
        entries[name] = (vm, fileoff)


def offset(va, length=8):
    matches = [s for s in segments if s[1] <= va and va+length <= s[1]+s[4]]
    assert len(matches) == 1
    _, vm, _, fileoff, _ = matches[0]
    return fileoff + va-vm


uuids = {}
for name, expected in {
    'com.apple.kernel': '1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
    'com.apple.driver.AppleACPIPlatform': '3426DAF3-5DEF-398B-A83C-6CA92D3E1689',
    'com.apple.driver.AppleACPIEC': '8D201147-40D9-31BE-8880-B6B935259404',
}.items():
    found = [str(uuid.UUID(bytes=data[p+8:p+24])).upper()
             for c, p, _ in commands(entries[name][1]) if c == 0x1b]
    assert found == [expected]
    uuids[name] = found[0]

# segment_offset is a VM offset from the top-level __TEXT, NOT a file offset.
# Boot KC __HIB in particular has a different mapping. SDK fixup-chains.h:
# format 11, stride 1, target 30 / cacheLevel 2 / next 12 / isAuth 1.
image_base = next(s[1] for s in segments if s[0] == '__TEXT')
cache0_base = next(s[1] for s in segments if s[0] == '__HIB')
header = struct.unpack_from('<7I', data, fixups)
assert header[0] == 0
starts = fixups + header[1]
assert struct.unpack_from('<I', data, starts)[0] == len(segments)
vtable = 0xffffff80015050a0
slots = {
    0x860: (0xffffff8001501e92, '__ZN11AppleACPIEC27prepareForSystemSleepPhase1EPjS0_Pbj'),
    0x868: (0xffffff8001502378, '__ZN11AppleACPIEC27prepareForSystemSleepPhase2Ej'),
    0x880: (0xffffff80015009bc, '__ZN11AppleACPIEC22UpdateDeepSleepFeatureEb'),
}
symbols = {}
for line in (HERE/'EC-symbols.txt').read_text().splitlines():
    parts = line.split()
    if len(parts) >= 3 and parts[0].startswith('ffffff'):
        symbols.setdefault(int(parts[0], 16), []).append(parts[-1])

rows = []
for slot, (expected, symbol) in slots.items():
    va = vtable + 16 + slot
    segment_index = next(i for i, s in enumerate(segments) if s[1] <= va < s[1]+s[2])
    rel = struct.unpack_from('<I', data, starts+4+segment_index*4)[0]
    assert rel
    at = starts + rel
    size, page_size, fmt, segrel, _, page_count = struct.unpack_from('<IHHQIH', data, at)
    assert fmt == 11 and page_size == 4096 and size >= 22+page_count*2
    segment_vm = (image_base+segrel) & ((1 << 64)-1)
    assert segment_vm == segments[segment_index][1]
    page = (va-segment_vm)//page_size
    assert page < page_count
    start = struct.unpack_from('<H', data, at+22+page*2)[0]
    assert start != 0xffff and not start & 0x8000
    pointer = segment_vm+page*page_size+start
    page_end = segment_vm+(page+1)*page_size
    members = set()
    while True:
        assert pointer+8 <= page_end and pointer not in members
        members.add(pointer)
        raw = struct.unpack_from('<Q', data, offset(pointer))[0]
        step = (raw >> 51) & 0xfff
        if not step:
            break
        pointer += step
    assert va in members
    raw = struct.unpack_from('<Q', data, offset(va))[0]
    assert ((raw >> 30) & 3) == 0 and raw >> 63 == 0
    target = cache0_base + (raw & 0x3fffffff)
    assert target == expected and symbol in symbols[target]
    rows.append({'slot': hex(slot), 'va': hex(va), 'file_offset': hex(offset(va)),
                 'format': fmt, 'chain_member': True, 'raw': hex(raw),
                 'decoded_target': hex(target), 'symbol': symbol})

checks = [
    (0xffffff8001473159, '4989f64889fb', 'registration keeps EC argument in r14 and expert in rbx'),
    (0xffffff8001473233, '4c89b3c8010000', 'expert+1c8 stores registered EC'),
    (0xffffff8001472ef2, '83f8037254', 'SMC notifier generation >=3 branch'),
    (0xffffff8001472f13, 'ff9080080000', 'SMC notifier calls EC vslot880'),
    (0xffffff8001473218, '83bbe401000003720b', 'registration generation >=3 branch'),
    (0xffffff80015009c0, '4088b773010000', 'UpdateDeepSleepFeature stores EC+173'),
    (0xffffff8001501ee1, 'f68773010000017409f687700100000174025dc3', 'phase1 has capability and activity guards'),
    (0xffffff8001501ff9, 'e8a2a0f7ff', 'gated phase1 calls native sleep type mapper'),
    (0xffffff800150221d, '8901418b4604488b4db8', 'gated phase1 writes output state, then accesses parameter type'),
    (0xffffff800147c2a2, '488bbbc80100004885ff740c488b074489f6ff9068080000', 'callback conditionally invokes EC phase2'),
    (0xffffff800147c2ba, '488bbbb00100004885ff740e488b07be800200e0ff9070080000', 'RTC message follows EC phase2 return'),
    (0xffffff800147c455, 'e8e66d06ff4889c74889c6e84ea50300', 'sleepPlatform installs wake handler and passes its result as both waking vectors'),
    (0xffffff80004e328d, 'be00200000', 'wake installer copies bootstrap to physical 0x2000'),
    (0xffffff80004e32c2, 'bf002800004c89f6ba04000000e88c5dfeff', 'wake installer writes four-byte protected entry address at physical 0x2800'),
    (0xffffff80004e32d4, '0f09b800200000', 'wake installer flushes caches and returns 0x2000'),
    (0xffffff80014b6a11, '458974240c', 'FACS setter writes low32 vector at offset0c'),
    (0xffffff80014b6a90, '48c7401800000000', 'native FACS setter unconditionally clears extended vector on this path'),
]
byte_results = []
for va, expected_hex, meaning in checks:
    expected = bytes.fromhex(expected_hex)
    actual = data[offset(va, len(expected)):offset(va, len(expected))+len(expected)]
    assert actual == expected, (hex(va), meaning, actual.hex(), expected_hex)
    byte_results.append({'va': hex(va), 'bytes': expected_hex, 'meaning': meaning, 'passed': True})
call = 0xffffff8001501ff9
mapper = call+5+struct.unpack_from('<i', data, offset(call+1, 4))[0]
assert mapper == 0xffffff800147c0a0

result = {
    'source': str(SOURCE), 'sha256': hashlib.sha256(data).hexdigest(), 'uuids': uuids,
    'image_text_base_for_chain_segments': hex(image_base),
    'cache0_HIB_base_for_pointer_targets': hex(cache0_base),
    'vtable': hex(vtable), 'slots': rows, 'exact_instruction_checks': byte_results,
    'phase1_mapper_call_target': hex(mapper),
    'EC_phase2_precedes_RTC_message_on_this_callback': True,
    'observed_failure_callback_argument': False,
    'observed_EC_capability_fields': False,
    'live_dispatch_attestation': False,
    'wake_vector_route': {
        'native_installer_return': '0x2000',
        'FACS_32bit_vector_on_non_null_path': '0x2000',
        'FACS_extended_vector_on_non_null_path': '0x0',
        'low_memory_bootstrap_copied_to': '0x2000',
        'protected_entry_storage': '0x2800, four bytes',
        'failure_boot_runtime_contents_observed': False,
        '32bit_target_truncation_or_corruption_proven': False,
    },
    'scope': 'Exact on-disk native UUIDs, encoded fixup chain membership, symbols and instructions. No live kernel memory access or target-code execution.',
    'physical_writes': [], 'power_actions': [],
}
(HERE/'EC-native-route-verification.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({'uuid_checks': len(uuids), 'vtable_chain_checks': len(rows),
                  'instruction_checks': len(byte_results), 'passed': True}))
