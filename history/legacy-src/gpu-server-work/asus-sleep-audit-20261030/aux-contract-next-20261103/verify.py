"""Offline exact-image recheck. No EFI, kernel, power, or device operations."""
from pathlib import Path
import hashlib
import importlib.util
import json
import struct

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
WORK = AUDIT.parent
spec = importlib.util.spec_from_file_location('macho_read', AUDIT / 'aux-vdd-contract-audit-20261102/macho_read.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
fb = reader.Image(WORK / 'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer', 'B96A8448-9D17-3F78-B76D-15A0B359A9A0')
ng = reader.Image(AUDIT / 'full-sleep-zero-v1/review-package/rollback/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen', 'B3665127-95AA-3C4A-8E14-FA46D01A8263')
old = json.loads((AUDIT / 'worker-pm-repair-20261103/aux/verification.json').read_text())
assert hashlib.sha256(fb.data).hexdigest() == old['framebuffer_sha256']
assert hashlib.sha256(ng.data).hexdigest() == old['NG_sha256']
images = {fb.uuid: fb, ng.uuid: ng}
for check in old['exact_checks']:
    if 'image_uuid' in check:
        image = images[check['image_uuid']]
        assert image.read(int(check['va'], 16), len(bytes.fromhex(check['bytes']))).hex() == check['bytes']
    else:
        fb.call(int(check['site'], 16), int(check['target'], 16)) if int(check['site'], 16) not in [0x1c4b2, 0x36f90] else ng.call(int(check['site'], 16), int(check['target'], 16))

# LC_DYSYMTAB external relocations resolve the zero displacements in the saved asm.
at = 32
for _ in range(struct.unpack_from('<I', fb.data, 16)[0]):
    command, size = struct.unpack_from('<II', fb.data, at)
    if command == 2:
        symoff, nsyms, stroff, strsize = struct.unpack_from('<4I', fb.data, at + 8)
    elif command == 0xb:
        extreloff, nextrel = struct.unpack_from('<2I', fb.data, at + 64)
    at += size
symbols = []
for index in range(nsyms):
    strx, ntype, sect, desc, value = struct.unpack_from('<IBBHQ', fb.data, symoff + index * 16)
    assert strx < strsize
    end = fb.data.index(b'\0', stroff + strx, stroff + strsize)
    symbols.append({'name': fb.data[stroff + strx:end].decode(), 'type': ntype, 'section': sect, 'value': value})
relocs = {}
for index in range(nextrel):
    address, flags = struct.unpack_from('<iI', fb.data, extreloff + index * 8)
    symbol_index = flags & 0xffffff
    assert symbol_index < nsyms
    relocs[address] = {'address': hex(address), 'symbol': symbols[symbol_index]['name'],
                       'type': flags >> 28, 'pcrel': (flags >> 24) & 1,
                       'length': (flags >> 25) & 3, 'external': (flags >> 27) & 1}
new_checks = []
for address in [0x76e4f, 0x76f59, 0x770c0, 0x771c5]:
    expected = {'address': hex(address), 'symbol': '_IOSleep', 'type': 2, 'pcrel': 1, 'length': 2, 'external': 1}
    assert relocs[address] == expected
    assert fb.read(address - 1, 5) == b'\xe8\0\0\0\0'
    new_checks.append({**expected, 'instruction_start': hex(address - 1), 'passed': True})

new_bytes = [
    (0x76e10, '41f6c608', 'VDD bit test in PP_CONTROL'),
    (0x76e16, '85c00f8896000000', 'Panel-on sign bit in PP_STATUS selects no-acquire branch'),
    (0x76e6f, '41beeb0200e0', 'VDD-already-on returns Aborted'),
    (0x76eb4, '41beeb0200e0', 'Panel-already-on returns Aborted'),
    (0x76ec6, '4183ce08', 'New acquisition sets VDD bit'),
    (0x76f86, '41bed60200e0', 'HPD timeout status'),
    (0x77097, '83e0f7', 'Native disable clears VDD bit'),
]
for address, data, meaning in new_bytes:
    assert fb.read(address, len(bytes.fromhex(data))).hex() == data
    new_checks.append({'address': hex(address), 'bytes': data, 'meaning': meaning, 'passed': True})

function_names = [
    '__ZN24AppleIntelBaseController15enableVDDForAuxEP14AppleIntelPort',
    '__ZN24AppleIntelBaseController16disableVDDForAuxEv',
    '__ZN14AppleIntelPort11getDDCBlockEjPhb',
    '__ZN21AppleIntelFramebuffer13getOnlineInfoEP21AppleIntelDisplayPathPhS2_',
]
text_symbols = [s for s in symbols if s['section'] == 1]
imports = {}
for name in function_names:
    matches = [s for s in text_symbols if s['name'] == name]
    assert len(matches) == 1
    start = matches[0]['value']
    end = min(s['value'] for s in text_symbols if s['value'] > start)
    selected = [v for k, v in relocs.items() if start <= k < end]
    imports[name] = {'start': hex(start), 'end_exclusive': hex(end), 'imports': selected,
                     'direct_imported_lock_function_found': any('lock' in v['symbol'].lower() for v in selected)}

source = AUDIT / 'fw-idle-awake-quiesce-20261103/project/src/NootedGreen/kern_gen11.cpp'
text = source.read_text()
route = '{"__ZN24AppleIntelBaseController15enableVDDForAuxEP14AppleIntelPort", releaseDoorbell}'
assert text.count(route) == 1
assert 'void Gen11::releaseDoorbell()' in text
result = {'scope': 'offline precise-image audit; no hardware execution',
          'native_uuid': fb.uuid, 'native_sha256': hashlib.sha256(fb.data).hexdigest(),
          'prior_exact_checks_reverified': len(old['exact_checks']), 'new_exact_checks': new_checks,
          'native_imports': imports, 'failed_candidate_source': str(source),
          'failed_candidate_source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
          'failed_candidate_still_has_void_AUX_stub': True,
          'installable_AUX_candidate': False,
          'limitation': 'No imported lock at these function bodies does not prove no caller-held, virtual-call, or deeper callee lock; no hardware or PM qualification.',
          'EFI_writes': [], 'power_actions': []}
(HERE / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'prior_checks': len(old['exact_checks']), 'new_checks': len(new_checks), 'installable': False}))
