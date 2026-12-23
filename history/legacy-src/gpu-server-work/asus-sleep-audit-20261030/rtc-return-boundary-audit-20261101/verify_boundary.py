"""Offline native byte contracts. No installation or live kernel/RTC access."""
from pathlib import Path
import hashlib
import json
import struct
import uuid

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT.parent / 'capture-channel-audit/late-stage-20261031'


class Image:
    def __init__(self, name, expected_uuid):
        self.path = NATIVE / (name + '-KC-view.macho')
        self.raw = self.path.read_bytes()
        self.segments = []
        self.uuid = None
        pos = 32
        for _ in range(struct.unpack_from('<I', self.raw, 16)[0]):
            command, size = struct.unpack_from('<II', self.raw, pos)
            if command == 0x19:
                va, _, fileoff, filesize = struct.unpack_from('<QQQQ', self.raw, pos + 24)
                self.segments.append((va, fileoff, filesize))
            elif command == 0x1b:
                self.uuid = str(uuid.UUID(bytes=self.raw[pos + 8:pos + 24])).upper()
            pos += size
        assert self.uuid == expected_uuid

    def read(self, address, count):
        for va, fileoff, filesize in self.segments:
            if va <= address and address + count <= va + filesize:
                return self.raw[fileoff + address - va:fileoff + address - va + count]
        raise ValueError(hex(address))


k = Image('kernel', '1291D44A-C0CD-3AC7-A9E4-CA2749B33959')
r = Image('AppleRTC', '0774141D-5C4D-3358-9664-E597F882147A')
a = Image('AppleACPIPlatform', '3426DAF3-5DEF-398B-A83C-6CA92D3E1689')
checks = []


def exact(image, address, value, meaning):
    data = bytes.fromhex(value)
    assert image.read(address, len(data)) == data
    checks.append({'module_uuid': image.uuid, 'address': hex(address), 'bytes': value, 'meaning': meaning})


def relative(image, address, opcode, target, meaning):
    data = image.read(address, 5)
    assert data[0] == opcode and address + 5 + struct.unpack_from('<i', data, 1)[0] == target
    checks.append({'module_uuid': image.uuid, 'address': hex(address), 'bytes': data.hex(), 'target': hex(target), 'meaning': meaning})


exact(k, 0xffffff8000aedfc0, 'ff90a0080000', 'CPU-number virtual slot before boot-CPU comparison')
exact(k, 0xffffff8000aedfd5, 'ff90a808000083f803', 'CPU-state virtual slot and running-state value3')
exact(k, 0xffffff8000aedfee, 'ff9078080000', 'nonboot halt virtual slot')
relative(k, 0xffffff8000aee04a, 0xe8, 0xffffff8000378b90, 'processor_doshutdown before next CPU')
relative(k, 0xffffff8000aee05e, 0xe9, 0xffffff8000aedf73, 'iterate CPU shutdown loop before boot CPU')
exact(k, 0xffffff8000aee096, 'ff9078080000', 'boot-CPU halt/platform path follows loop')
exact(k, 0xffffff8000378d40, '4584e47429', 'non-special shutdown branch goes toward cpu_exit_wait')
relative(k, 0xffffff8000378dd1, 0xe8, 0xffffff80004bb0b0, 'cpu_exit_wait on non-special shutdown path')
exact(a, 0xffffff800148095f, 'f683b800000001', 'AppleACPICPU chooses boot/platform path by object flag')
relative(a, 0xffffff8001480980, 0xe8, 0xffffff800147c35c, 'boot CPU enters sleepPlatform')

relative(r, 0xffffff8001c2117d, 0xe8, 0xffffff80004ca920, 'trace releases its own RTC spin lock')
relative(r, 0xffffff8001c21185, 0xe8, 0xffffff80004cd010, 'trace restores prior IF state')
relative(r, 0xffffff8001c21197, 0xe8, 0xffffff8001c20d6e, 'trace may still call updateChecksum before RET')
relative(r, 0xffffff8001c20d96, 0xe8, 0xffffff80004ca860, 'updateChecksum first lock acquisition')
relative(r, 0xffffff8001c20da9, 0xe8, 0xffffff80004ca920, 'updateChecksum first release')
relative(r, 0xffffff8001c20e25, 0xe8, 0xffffff80004ca860, 'updateChecksum second lock acquisition')
relative(r, 0xffffff8001c20e6e, 0xe8, 0xffffff80004ca920, 'updateChecksum final release')
relative(r, 0xffffff8001c20e84, 0xe9, 0xffffff80004cd010, 'updateChecksum tail restores prior IF before returning')
exact(r, 0xffffff8001c2129d, '4883c4385b415c415d415e415f5dc3', 'trace full epilogue/RET follows all above paths')
exact(r, 0xffffff8001c210c0, '41bd0e000000', 'integrated CRC range begins at0E, excluding StatusC')
exact(r, 0xffffff8001c21124, '4981fd00010000', 'integrated CRC range ends before100')
exact(r, 0xffffff8001c20db6, '41be0e000000', 'fallback CRC range also starts at0E')
exact(r, 0xffffff8001c20e08, '4181fe00010000', 'fallback CRC range ends before100')
for address, value in [(0xffffff8001c2113a,'be58000000'), (0xffffff8001c2114b,'be59000000'),
                       (0xffffff8001c20e40,'be58000000'), (0xffffff8001c20e51,'be59000000')]:
    exact(r, address, value, 'unpatched source checksum write selector; live FFFF patch must be checked separately')
exact(k, 0xffffff8000b4480b, '410fb6c583f81f', 'registration parser tests low phase byte for1F')
exact(k, 0xffffff8000b44965, '4889d848c1e0204589ee4909c6', 'registration combines full source words into64-bit saved status')
exact(k, 0xffffff8000b449ac, 'b940000000', 'PMStatusCode property has64-bit width')

result = {
    'checks': checks, 'check_count': len(checks),
    'source_images': {x.path.name: {'uuid': x.uuid, 'sha256': hashlib.sha256(x.raw).hexdigest()} for x in (k, r, a)},
    'rtc_own_lock_released_by_full_return': True,
    'interrupt_state_restored_to_entry_value_not_forced_enabled': True,
    'original_cpu_shutdown_loop_precedes_platform_call': True,
    'all_other_cpus_stopped_verified_live': False,
    'checksum_protection_verified_live': False,
    'additional_late_rtc_call_qualified': False,
    'preserving_B7_alone_preserves_entire_PMStatusCode': False,
    'scope': 'Static control-flow contracts only. Exact runtime virtual dispatch, boot CPU identity, IF/CPU/epoch and live checksum patches remain mandatory gates.',
    'physical_writes': [], 'power_actions': []
}
(ROOT / 'boundary-verification.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'exact_contracts_passed': len(checks), 'late_call_qualified': False, 'whole_status_preserved_by_B7_only': False}))
