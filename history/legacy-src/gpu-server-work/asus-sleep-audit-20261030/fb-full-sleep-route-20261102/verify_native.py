#!/usr/bin/env python3
"""Exact offline framebuffer power transition and proposed hook-boundary audit."""
from pathlib import Path
import hashlib
import json
import struct
import uuid

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]
BASE = WORK/'asus-upgrade-20261029/backup/Library/Extensions'


class Image:
    def __init__(self, path, expected):
        self.path = path
        self.data = path.read_bytes()
        assert struct.unpack_from('<I', self.data)[0] == 0xfeedfacf
        self.segments = []
        at = 32
        uuids = []
        for _ in range(struct.unpack_from('<I', self.data, 16)[0]):
            c, n = struct.unpack_from('<II', self.data, at)
            assert n >= 8 and at+n <= len(self.data)
            if c == 0x19:
                self.segments.append(struct.unpack_from('<4Q', self.data, at+24))
            elif c == 0x1b:
                uuids.append(str(uuid.UUID(bytes=self.data[at+8:at+24])).upper())
            at += n
        assert uuids == [expected]
        self.uuid = expected

    def read(self, va, n):
        matches = [s for s in self.segments if s[0] <= va and va+n <= s[0]+s[3]]
        assert len(matches) == 1
        vm, _, off, _ = matches[0]
        return self.data[off+va-vm:off+va-vm+n]

    def call(self, va, target):
        data = self.read(va, 5)
        assert data[0] == 0xe8 and va+5+struct.unpack_from('<i', data, 1)[0] == target
        return {'site': hex(va), 'target': hex(target), 'bytes': data.hex(), 'passed': True}


fb = Image(BASE/'AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer',
           'B96A8448-9D17-3F78-B76D-15A0B359A9A0')
edges = [fb.call(a, b) for a, b in [
    (0x376b6, 0x3788c), (0x3771f, 0x3788c), (0x37727, 0x37e44),
    (0x376da, 0x396ae), (0x376e2, 0x383a8), (0x37705, 0x383a8),
    (0x37748, 0x396ae), (0x37769, 0x37e44),
]]
checks = [
    (0x37688, '85db743183fb01745883fb027576', 'dispatches on old FB power state0/1/2'),
    (0x3769d, '4585f674734183fe010f8582000000', 'oldWake2/newSleep0 reaches exitWake then enterSleep'),
    (0x37788, '4589b784420000', 'writes requested state after lifecycle calls'),
]
checked = []
for va, raw, meaning in checks:
    actual = fb.read(va, len(bytes.fromhex(raw)))
    assert actual == bytes.fromhex(raw), (hex(va), actual.hex(), raw)
    checked.append({'va': hex(va), 'bytes': raw, 'meaning': meaning, 'passed': True})

tgl = Image(BASE/'AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics',
            'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D')
assert tgl.read(0x28916, 5) == tgl.read(0x2897a, 5) == bytes.fromhex('554889e553')
assert tgl.read(0x28997, 2) == bytes.fromhex('75ec')
branch_target = 0x28999+struct.unpack('<b', tgl.read(0x28998, 1))[0]
assert branch_target == 0x28985
assert 0x2897a+5 <= branch_target < 0x2897a+14
result = {
    'framebuffer': {'source': str(fb.path), 'uuid': fb.uuid, 'sha256': hashlib.sha256(fb.data).hexdigest()},
    'call_edges': edges, 'instruction_checks': checked,
    'state_transition_call_order': {
        'Wake2_to_Sleep0': ['prepareToExitWake', 'prepareToEnterSleep'],
        'Doze1_to_Sleep0': ['prepareToEnterSleep'],
        'Sleep0_to_Wake2': ['prepareToExitSleep', 'prepareToEnterWake'],
        'Doze1_to_Wake2': ['prepareToEnterWake'],
    },
    'source_lifecycle_order_comment_is_not_native_order': True,
    'existing_FBDPMS_wrapper_can_bypass_this_function_for_FB0': True,
    'actual_failed_sleep_participation_observed': False,
    'new_witness_hook_boundary': {
        'TGL_uuid': tgl.uuid, 'will_prefix5': tgl.read(0x28916, 5).hex(),
        'did_prefix5': tgl.read(0x2897a, 5).hex(),
        'did_backedge_site': '0x28997', 'did_backedge_target': hex(branch_target),
        'backedge_target_inside_14_byte_entry_replacement': True,
        'backedge_target_outside_5_byte_entry_replacement': True,
        'safe_live_trampoline_qualification_completed': False,
        'hook_installed': False,
    },
    'sleep_root_cause_proven': False, 'physical_EFI_writes': [], 'power_actions': [],
}
(HERE/'native-verification.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({'call_edges': len(edges), 'instruction_groups': len(checked),
                  '14_byte_wake_entry_hazard_identified': True, 'power_actions': []}))
