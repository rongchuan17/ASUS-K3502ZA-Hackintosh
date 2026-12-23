"""Offline exact-image mapping/prologue audit; no kernel memory or EFI access."""
from pathlib import Path
import hashlib
import json
import re
import struct
import subprocess
import uuid

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT.parent/'capture-channel-audit/late-stage-20261031'


class View:
    def __init__(self, name):
        self.path = NATIVE/(name+'-KC-view.macho')
        self.raw = self.path.read_bytes()
        self.segments = []
        self.uuid = None
        off = 32
        for _ in range(struct.unpack_from('<I', self.raw, 16)[0]):
            command, size = struct.unpack_from('<II', self.raw, off)
            if command == 0x19:
                va, _, fo, fs = struct.unpack_from('<QQQQ', self.raw, off+24)
                self.segments.append((va, fo, fs))
            if command == 0x1b:
                self.uuid = str(uuid.UUID(bytes=self.raw[off+8:off+24])).upper()
            off += size
        syms = subprocess.run(['nm', '-n', str(self.path)], capture_output=True, text=True, check=True).stdout
        self.symbols = {}
        for line in syms.splitlines():
            match = re.match(r'^([0-9a-f]{16})\s+.+?\s+(\S+)$', line)
            if match:
                self.symbols[match[2]] = int(match[1], 16)

    def read(self, address, length):
        for va, fo, fs in self.segments:
            if va <= address and address+length <= va+fs:
                return self.raw[fo+address-va:fo+address-va+length]
        raise ValueError(hex(address))


views = {name:View(name) for name in ['kernel', 'AppleACPIPlatform', 'AppleRTC']}
k = views['kernel']
assert k.uuid == '1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
checks = []


def exact(address, expected):
    data = bytes.fromhex(expected)
    assert k.read(address, len(data)) == data
    checks.append({'address':hex(address), 'bytes':expected})


def rip(address, opcode, target):
    data = k.read(address, len(bytes.fromhex(opcode))+4)
    assert data[:-4] == bytes.fromhex(opcode)
    actual = address+len(data)+struct.unpack_from('<i', data, len(data)-4)[0]
    assert actual == target
    checks.append({'address':hex(address), 'rip_target':hex(target), 'bytes':data.hex()})


idle = k.symbols['_IdlePML4']
store = k.symbols['_kernel_pmap_store']
rip(0xffffff80004abf81, '488b05', idle)
rip(0xffffff80004abf88, '488905', store+0x50)
rip(0xffffff80004abf8f, '488905', store+0x58)
exact(0xffffff80004abf96, '89c0')
rip(0xffffff80004abf98, '488905', store+0x40)
rip(0xffffff80004abf9f, '488905', store+0x48)
rip(0xffffff80004ab569, '488b0d', store+0x50)
exact(0xffffff80004ab570, '488b91f80f0000488990f80f0000')
exact(0xffffff80004ab57e, '488b91f00f0000488990f00f0000')
rip(0xffffff80004e34e8, '488b05', idle)
exact(0xffffff80004e34ef, '488b88f80f0000488908')
exact(0xffffff80004e34f9, '0f20db')
rip(0xffffff80004e34fc, '8b05', idle)
exact(0xffffff80004e3502, '0f22d8')
exact(0xffffff80004e3510, 'e8fb6be0ff')
rip(0xffffff80004e3542, '488b05', idle)
exact(0xffffff80004e3549, '48c70000000000')
exact(0xffffff80004e3550, '89d80f22d8')
rip(0xffffff80002ea12c, '488925', 0xffffff80001ab014)
exact(0xffffff80002ea1c4, 'ffd6')
exact(0xffffff80002ea1c6, 'e9ae000000')
rip(0xffffff80002ea279, '488b25', 0xffffff80001ab014)
exact(0xffffff80002ea280, '415f415e415d415c415b415a415941585f5e5d5a595b589dc9c3')


def instructions(stem, symbol):
    path = ROOT/(stem+'-'+symbol+'.asm')
    text = subprocess.run(['/usr/bin/objdump', '--macho', '--disassemble', '--dis-symname',
                           symbol, str(views[stem].path)], capture_output=True, text=True, check=True).stdout
    path.write_text(text)
    rows = []
    for line in text.splitlines():
        fields = line.split('\t')
        if len(fields) >= 3 and re.fullmatch(r'[0-9a-f]{16}:', fields[0]):
            address = int(fields[0][:-1], 16)
            data = bytes.fromhex(fields[1])
            assert views[stem].read(address, len(data)) == data
            rows.append((address, data, '\t'.join(fields[2:])))
    start = views[stem].symbols[symbol]
    assert rows and rows[0][0] == start
    return rows


def prefix(stem, symbol, minimum):
    rows = instructions(stem, symbol)
    start = rows[0][0]
    copied = bytearray()
    hazards = []
    for address, data, asm in rows:
        assert address == start+len(copied)
        copied.extend(data)
        mnemonic = asm.split()[0]
        if '%rip' in asm or mnemonic.startswith(('call', 'j', 'ret', 'loop')):
            hazards.append({'address':hex(address), 'asm':asm})
        if len(copied) >= minimum:
            break
    return {'symbol':symbol, 'image':stem, 'address':hex(start), 'minimum_patch_bytes':minimum,
            'copied_bytes':len(copied), 'prefix':copied.hex(), 'hazards':hazards,
            'copied_prologue_position_independent':not hazards}


chosen = [('kernel', '_acpi_sleep_cpu'), ('kernel', '_acpi_idle_kernel'),
          ('AppleACPIPlatform', '__ZN23AppleACPIPlatformExpert25handleSleepKernelCallbackEPv'),
          ('AppleRTC', '__ZN8AppleRTC19rtcRecordTracePointEjjj'),
          ('AppleACPIPlatform', '_AcpiHwLegacySleep'), ('AppleACPIPlatform', '_AcpiHwExtendedSleep'),
          ('AppleACPIPlatform', '_AcpiHwWrite'), ('AppleACPIPlatform', '_AcpiWrite')]
contracts = [prefix(stem, symbol, n) for stem, symbol in chosen for n in (5, 6, 14)]
assert len(contracts) == 24 and all(row['copied_prologue_position_independent'] for row in contracts)
alternatives = [prefix(stem, symbol, 14) for stem, symbol in [
    ('AppleRTC', '__ZN8AppleRTC14setAlarmEnableEj'),
    ('AppleACPIPlatform', '_AcpiHwWritePm1Control'),
    ('AppleACPIPlatform', '_AcpiEnterSleepState')]]
assert all(not row['copied_prologue_position_independent'] for row in alternatives)

# Verify exact direct native callers used to filter the larger, movable write functions.
calls = [(0xffffff80014b56ef, '_AcpiHwWrite', 'PM1A', 0xffffff80014b56f4),
         (0xffffff80014b572f, '_AcpiHwWrite', 'PM1B', 0xffffff80014b5734),
         (0xffffff80014b4628, '_AcpiWrite', 'ExtendedSleepControl', 0xffffff80014b462d)]
filters = []
a = views['AppleACPIPlatform']
for address, symbol, role, ret in calls:
    data = a.read(address, 5)
    assert data[0] == 0xe8 and address+5 == ret
    assert address+5+struct.unpack_from('<i', data, 1)[0] == a.symbols[symbol]
    filters.append({'call_address':hex(address), 'return_address':hex(ret),
                    'target':symbol, 'role':role, 'bytes':data.hex()})

result = {'analysis_only':True, 'image_identities':{
    name:{'path':str(view.path), 'uuid':view.uuid, 'sha256':hashlib.sha256(view.raw).hexdigest()}
    for name, view in views.items()}, 'mapping_and_restore_checks':checks,
    'kernel_pmap_store':hex(store), 'IdlePML4_symbol':hex(idle),
    'kernel_pmap_pml4_offset_from_exact_instructions':'0x50',
    'kernel_pmap_cr3_offset_from_exact_instructions':'0x40',
    'kernel_and_kext_pml4_indices_copied':[511, 510],
    'prospective_prologue_contracts':contracts, 'rejected_plain_14_byte_copy_sites':alternatives,
    'native_write_caller_filters':filters,
    'saved_rsp_location':hex(0xffffff80001ab014),
    'restore_can_bypass_callback_frames':True,
    'planned_lowlevel_return_marker':'after forwarding acpi_sleep_cpu, not after the nested ACPI callback',
    'return_marker_is_not_proof_of_real_sleep':True,
    'live_pmap_code_stack_buffer_mapping_qualified':False, 'hooks_built':False,
    'physical_writes':[], 'power_actions':[]}
(ROOT/'audit.json').write_text(json.dumps(result, indent=2)+'\n')
header = ['// Analysis-only exact-image contracts. Addresses are unslid, never runtime patch addresses.',
          '#pragma once', '#include <stdint.h>']
for index, row in enumerate(contracts[2::3]):
    values = ','.join('0x'+row['prefix'][i:i+2] for i in range(0, len(row['prefix']), 2))
    header += ['// '+row['symbol'], f'static const uint8_t asus_audit_prefix_{index}[] = {{{values}}};']
(ROOT/'prospective-prefix-contracts.h').write_text('\n'.join(header)+'\n')
print(json.dumps({'native_mapping_restore_checks':len(checks), 'movable_prologue_contracts':len(contracts),
                  'rejected_long_copy_sites':len(alternatives), 'native_caller_filters':len(filters),
                  'live_mapping_qualified':False, 'hooks_built':False}))
