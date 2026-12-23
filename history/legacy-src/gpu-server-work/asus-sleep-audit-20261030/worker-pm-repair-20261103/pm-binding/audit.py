#!/usr/bin/env python3
"""Verify saved, UUID-matched PM/submission boundaries. Analysis only.

Reads an existing System KC solely to verify chained-pointer membership and its
archived hash. Writes reports beside this script. Never loads or patches code.
"""
from pathlib import Path
import hashlib
import json
import re
import struct
import uuid

OUT = Path(__file__).resolve().parent
AUDIT = OUT.parents[1]
WORK = AUDIT.parent
OLD = AUDIT / 'worker-pm-audit-20261031'


class Mach:
    def __init__(self, path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        self.segments = []
        self.symbols = {}
        self.uuid = None
        assert struct.unpack_from('<I', self.data)[0] == 0xfeedfacf
        off = 32
        symtab = None
        for _ in range(struct.unpack_from('<I', self.data, 16)[0]):
            cmd, size = struct.unpack_from('<II', self.data, off)
            assert size >= 8
            if cmd == 0x19:
                self.segments.append(struct.unpack_from('<QQQQ', self.data, off + 24))
            if cmd == 0x1b:
                self.uuid = str(uuid.UUID(bytes=self.data[off+8:off+24])).upper()
            if cmd == 2:
                symtab = struct.unpack_from('<IIII', self.data, off + 8)
            off += size
        assert symtab
        syms, count, strings, strsize = symtab
        for i in range(count):
            index, typ, sect, desc, value = struct.unpack_from('<IBBHQ', self.data, syms + 16*i)
            if index and value:
                name = self.data[strings+index:strings+strsize].split(b'\0', 1)[0].decode()
                self.symbols.setdefault(value, []).append(name)

    def offset(self, va, length=1):
        found = [fo+va-vm for vm, size, fo, filesize in self.segments
                 if vm <= va and va+length <= vm+filesize]
        assert len(found) == 1, hex(va)
        return found[0]

    def read(self, va, length):
        off = self.offset(va, length)
        return self.data[off:off+length]

    def pointer(self, va):
        return struct.unpack('<Q', self.read(va, 8))[0]

    def call(self, va):
        raw = self.read(va, 5)
        assert raw[0] == 0xe8, hex(va)
        return va + 5 + struct.unpack('<i', raw[1:])[0]


tgl = Mach(WORK / 'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
acc = Mach(OLD / 'IOAcceleratorFamily2-ANALYSIS-ONLY-KC-view.macho')
graphics = Mach(OLD / 'IOGraphicsFamily-ANALYSIS-ONLY.macho')
assert tgl.uuid == 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D'
assert acc.uuid == '6C4A16B1-66DC-3A8B-9F0B-D3E027B16EB1'
assert graphics.uuid == '74AA6483-8AB4-3A94-8143-5E306C16D7DA'

checks = []


def sig(image, va, expected, meaning):
    wanted = bytes.fromhex(expected)
    raw = image.read(va, len(wanted))
    assert raw == wanted, (meaning, hex(va), raw.hex(), expected)
    checks.append({'image': image.uuid, 'va': hex(va), 'bytes': raw.hex(), 'meaning': meaning})


def call(image, va, target, meaning):
    assert image.call(va) == target, (meaning, hex(image.call(va)), hex(target))
    checks.append({'image': image.uuid, 'va': hex(va), 'bytes': image.read(va, 5).hex(),
                   'target': hex(target), 'meaning': meaning})


# Current outer notification: the handler releases accelerator+88 before calling
# the PM wrapper, and that wrapper takes the same lock before the TGL virtual.
call(acc, 0x14bae704, 0x10012, 'display handler accelerator IOLockLock')
call(acc, 0x14bae764, 0x10018, 'display handler accelerator IOLockUnlock before event dispatch')
call(acc, 0x14bae869, 0x14ba6144, 'event 3 calls outer system_will_sleep')
sig(acc, 0x14bae85a, '31d248837dc8000f95c2be03000000', 'WillSleep forwards event=3 and bool(argument!=0)')
call(acc, 0x14ba618e, 0x10012, 'outer sleep takes accelerator+88')
sig(acc, 0x14ba61cf, 'ff90d8090000', 'TGL WillSleep is called under accelerator+88')
call(acc, 0x14ba627c, 0x10018, 'outer sleep releases accelerator+88')
call(acc, 0x14ba63ee, 0x10012, 'outer wake takes accelerator+88')
sig(acc, 0x14ba642c, 'ff90e0090000', 'TGL DidWake is called under accelerator+88')
call(acc, 0x14ba6573, 0x10018, 'outer wake releases accelerator+88')
sig(acc, 0x14ba61b6, 'ff9050080000', 'outer slot850 is only lock tracing hook')
sig(acc, 0x14ba6267, 'ff9058080000', 'outer slot858 is only unlock tracing hook')

# Match this particular KC and prove each decoded vtable location is a real
# format11 chain member, rather than applying a low-bit mask to arbitrary data.
kcmeta = json.loads((OLD / 'kc-view-identity.json').read_text())
kcpath = Path(kcmeta['source'])
kc = kcpath.read_bytes()
assert hashlib.sha256(kc).hexdigest() == kcmeta['source_sha256']
subheader = int(kcmeta['header_offset'], 16)
assert struct.unpack_from('<I', kc, subheader)[0] == 0xfeedfacf
off = subheader + 32
fixup = None
for _ in range(struct.unpack_from('<I', kc, subheader + 16)[0]):
    cmd, size = struct.unpack_from('<II', kc, off)
    if cmd == 0x80000034:
        fixup = struct.unpack_from('<I', kc, off+8)[0]
    off += size
assert fixup is not None
header = struct.unpack_from('<7I', kc, fixup)
assert header[0] == 0
starts = fixup+header[1]
members = set()
assert struct.unpack_from('<I', kc, starts)[0] == len(acc.segments)
image_base = int(kcmeta['preferred_va'], 16)
for i in range(len(acc.segments)):
    rel = struct.unpack_from('<I', kc, starts+4+4*i)[0]
    if not rel:
        continue
    at = starts+rel
    size, page, fmt, segment, maxptr, count = struct.unpack_from('<IHHQIH', kc, at)
    assert fmt == 11 and page == 4096 and size >= 22+2*count
    segment_vm = image_base + segment
    assert segment_vm == acc.segments[i][0]
    for j in range(count):
        first = struct.unpack_from('<H', kc, at+22+2*j)[0]
        if first == 0xffff:
            continue
        assert not first & 0x8000
        loc = segment_vm+j*page+first
        end = segment_vm+(j+1)*page
        while True:
            assert loc+8 <= end and loc not in members
            members.add(acc.offset(loc, 8))
            raw = struct.unpack_from('<Q', kc, acc.offset(loc, 8))[0]
            step = (raw >> 51) & 0xfff
            if not step:
                break
            loc += step

vtable = []
# This analysis view retains collection-relative segment file offsets. Its
# relocated header is at file offset zero; adding the original sub-header
# offset again would double-count it and attest an unrelated location.
acc_header = int(kcmeta['header_offset'], 16)


def acc_slot(slot, target, meaning):
    va = 0x14be08e0+16+slot
    loc = acc.offset(va, 8)
    assert loc in members, hex(loc)
    raw = acc.pointer(va)
    assert struct.unpack_from('<Q', kc, loc)[0] == raw
    assert not raw >> 63 and ((raw >> 30) & 3) == 1
    decoded = raw & 0x3fffffff
    assert decoded == target
    vtable.append({'addresspoint_slot': hex(slot), 'va': hex(va), 'kc_file_offset': hex(loc),
                   'raw': hex(raw), 'format': 11, 'cache_level': 1,
                   'target': hex(decoded), 'symbols': acc.symbols.get(decoded), 'meaning': meaning})


acc_slot(0x850, 0x14ba7100, 'acceleratorDidLock; conditional ktrace only')
acc_slot(0x858, 0x14ba712c, 'acceleratorWillUnlock; conditional ktrace only')
acc_slot(0x948, 0x14ba5348, 'unwireAllVidMemory; not engine stop')
acc_slot(0x978, 0x14ba5c2c, 'unwireAllSysMemory; not GPU idle')
acc_slot(0x9d8, 0x14ba5eb2, 'base systemWillSleep reached by TGL base-vtable+9e8')
acc_slot(0x9e0, 0x14ba60c0, 'base systemDidWake reached by TGL base-vtable+9f0')
sig(tgl, 0x28950, '488b0551f809004889dfff90e8090000', 'TGL uses base vtable ABI symbol plus9e8')
sig(tgl, 0x289c6, '488b05dbf709004889df4883c4085b5dffa0f0090000', 'TGL tail calls base-vtable+9f0')
relocs = (OLD / 'tgl-relocations.txt').read_text()
assert re.search(r'^000c81a8 .*__ZTV22IOGraphicsAccelerator2$', relocs, re.M)
assert tgl.pointer(0xd1060+16+0x9d8) == 0x28916
assert tgl.pointer(0xd1060+16+0x9e0) == 0x2897a

# Native close/open flags, actual inner operations, and teardown lifetime.
sig(acc, 0x14ba6216, '83c801', 'outer sets sleeping flag0x1 only after TGL WillSleep')
sig(acc, 0x14ba71aa, '80a3780c0000fd', 'disableAccelerator clears enabled flag0x2')
sig(acc, 0x14ba717e, '808b780c000002', 'enableAccelerator sets enabled flag0x2')
sig(tgl, 0x267bc, '488bbf88000000', 'stopGraphicsEngine tests accelerator+88')
assert '_IOLockTryLock' in relocs
sig(tgl, 0x267c8, '85c00f8594000000', 'successful trylock takes cold panic path; normal expects caller-held lock')
call(tgl, 0x2645e, 0x267ac, 'IOService stop calls stopGraphicsEngine before dependency release')
sig(tgl, 0x26419, '498bbf88000000', 'IOService stop takes accelerator+88 before native engine stop')
sig(tgl, 0x264b2, '498bbf88000000', 'IOService stop unlocks before releasing scheduler/bridge/etc')
sig(tgl, 0x26598, '498bbf50120000', 'conditional scheduler release starts after native engine stop')
sig(tgl, 0x265b5, '498bbf48120000', 'bridge release starts after native engine stop')
call(tgl, 0x23de3, 0x23dfe, 'free unregisters framebuffer controller then tailcalls base free')
sig(tgl, 0x28997, '75ec', 'DidWake backedge targets28985 inside first14-byte patch region')
sig(tgl, 0x3916d, 'e902efffff', 'scheduler DidWake tailcalls resetCommandStreamersOnWake')
call(tgl, 0x3809d, 0x3a292, 'resetCommandStreamersOnWake invokes per-CS resetOnWake')

# Native start can submit its own stamp commands before returning; post-start is
# too late for a general "before any first submission" GGTT repair.
sig(tgl, 0x25100, '554889e54157415641554154534883ec18', 'exact startGraphicsEngine entry independent of old otool jump-table desync')
sig(tgl, 0x25c4d, 'e800000000', 'start enables accelerator via external branch relocation')
assert re.search(r'^00025c4e .*__ZN22IOGraphicsAccelerator217enableAcceleratorEv$', relocs, re.M)
for va in (0x25df4, 0x25e10, 0x25e2c):
    call(tgl, va, 0x4c506, 'native start internal submitStampCommand before return')
sig(tgl, 0x4c515, 'f680780c000002', 'submitStampCommand checks enabled flag0x2')
sig(tgl, 0x4c574, 'ff9038010000', 'stamp path calls ring vtable138')
sig(tgl, 0x4347e, 'ff9048010000', 'submitToRing calls actual scheduler push at vtable148')
assert tgl.pointer(0xd3940+16+0x148) == 0x38c52
ring_vtables = {'base': 0xd5640, 'main': 0xdf4e0, 'blit': 0xd7160,
                'media': 0xd8ed0, 'vebox': 0xd5f70, 'compute': 0xd6ed8}
for name, address in ring_vtables.items():
    assert tgl.pointer(address+16+0x138) == 0x432e8, name
call(tgl, 0x38d4a, 0x37edc, 'scheduler push notifies CS')
sig(tgl, 0x37f3a, 'e93b2b0000', 'notify tailcalls contextSwitchInterruptOccurred')
call(tgl, 0x39d5f, 0x3b084, 'CS software interrupt enters schedDispatch')
call(tgl, 0x3b1a3, 0x3b3b6, 'schedDispatch dequeues ExecList')
assert '__ZN26IGHardwareCommandStreamer515dequeueExecListEj' in tgl.symbols[0x3b3b6]
call(tgl, 0x3b47a, 0x3b9d2, 'dequeue submits prepared list')
call(tgl, 0x3ba68, 0x3a65a, 'prepared list enters existing xeCs5Submit target')
call(tgl, 0x3a526, 0x3a65a, 'GPU reset replay also enters submitExecList')
sig(tgl, 0x3aa21, '891c30', 'submitExecList writes descriptor low to dynamic ELSP')
sig(tgl, 0x3aa28, '895c3004', 'submitExecList writes descriptor high')
sig(tgl, 0x3aa39, 'c7040801000000', 'submitExecList writes dynamic EL_CTRL load')

source = AUDIT / 'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'
code = source.read_text()
assert '{"__ZN26IGHardwareCommandStreamer514submitExecListEj", xeCs5Submit, gOrgCs5Submit}' in code
assert 'if (checkKernelArgument("-ngreenxefix"))' in code

inputs = [tgl.path, acc.path, graphics.path, source, OLD/'tgl-relocations.txt',
          OLD/'branch-stub-resolved.json', OLD/'kc-view-identity.json']
result = {
    'analysis_only': True, 'checks_passed': len(checks),
    'input_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
    'identities': {str(m.path): m.uuid for m in (tgl, acc, graphics)},
    'kc_sha256': hashlib.sha256(kc).hexdigest(), 'kc_format11_chain_members': len(members),
    'checks': checks, 'base_vtable_targets': vtable,
    'ring138_all_saved_classes_target_submitToRing': list(ring_vtables),
    'conclusions': {
        'outer_entry_before_its_accelerator88_lock': True,
        'outer_entry_proven_free_of_all_other_locks': False,
        'inner_TGL_PM_holds_accelerator88': True,
        'slot850_or858_closes_submission': False,
        'WillSleep_timer_cancel_proves_custom_workers_drained': False,
        'innerWillSleep_proves_GPU_idle': False,
        'post_start_GGTT_guard_precedes_all_native_start_submissions': False,
        'native_scheduler5_stamp_path_reaches_existing_submitExecList': True,
        'all_possible_hardware_or_display_fetches_proven_covered': False,
        'safe_complete_PM_binding_qualified': False,
    },
    'limitations': [
        'Static UUID-matched images and saved source only; no failure-window execution attestation.',
        'submitExecList coverage proves the enumerated native scheduler5 stamp/reset routes, not every indirect control transfer or display fetch.',
        'A per-submit PTE repair needs forcewake/domain readiness, serialization against all PTE writers, and protection of already-running commands; wrapper entry alone supplies none of those proofs.',
        'A cancel_wait point requires body dependencies after ownership repair, sleepable caller context, and no relevant caller-held lock cycle.',
        'Normal DidWake/engine-start success is not alone same-epoch domain readiness or cancelled-sleep evidence.',
    ],
    'physical_writes': [], 'power_actions': [],
}
(OUT/'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')

# Keep short address-bounded excerpts. The large historical otool output can
# desynchronize over a preceding data table; exact signatures above are decisive.
for name, textfile, ranges in [
    ('tgl-pm-and-submission.asm', OLD/'tgl-full.asm', [(0x23dda,0x23dfe),(0x25100,0x2514b),
        (0x25c3e,0x25d61),(0x25ddd,0x25e31),(0x263c8,0x264c5),(0x26598,0x265d2),
        (0x267ac,0x26870),(0x28916,0x28a00),(0x37edc,0x37f40),(0x38d42,0x38d64),
        (0x3913c,0x39172),(0x3a51e,0x3a52b),(0x3aa02,0x3aa55),(0x3b19d,0x3b1a8),
        (0x3b46f,0x3b485),(0x3ba62,0x3ba6d),(0x43453,0x43484),(0x4c506,0x4c596)]),
    ('ioaccel-locks-and-base-pm.asm', OLD/'ioaccel-full.asm', [(0x14ba5eb2,0x14ba6041),
        (0x14ba60c0,0x14ba6137),(0x14ba6144,0x14ba62a6),(0x14ba63a0,0x14ba6441),
        (0x14ba654f,0x14ba65ac),(0x14ba7100,0x14ba71b8),(0x14bae6e7,0x14bae777),
        (0x14bae835,0x14bae86e)]),
]:
    lines = textfile.read_text().splitlines()
    selected = []
    for lo, hi in ranges:
        selected.append(f'\n# [{lo:#x}, {hi:#x})')
        for line in lines:
            match = re.match(r'^([0-9a-f]{16})\s', line)
            if match and lo <= int(match[1],16) < hi:
                selected.append(line)
    (OUT/name).write_text('\n'.join(selected)+'\n')
print(json.dumps({'pass': True, 'checks': len(checks), 'vtable_members': len(vtable),
                  'complete_PM_binding_qualified': False, 'output': str(OUT)}, ensure_ascii=False))
