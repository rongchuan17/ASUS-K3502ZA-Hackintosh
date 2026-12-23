"""Read-only audit of the exact loaded USB firmware-patcher KC image."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json, struct

OUT = Path(__file__).resolve().parent
# Reuse just the parser definitions. Do not run audit.py's top-level analysis.
scope = {'__file__': str(OUT / 'audit.py')}
exec((OUT / 'audit.py').read_text().split('boot=Collection(BOOT);')[0], scope)
name = 'com.apple.driver.usb.realtek8153patcher'
expected = '4E173EA0-F553-35C8-B8A2-F5C89FF40DB0'
scope['EXPECTED'][name] = expected
kc = scope['Collection'](scope['BOOT'])
image = kc.image(name)
loaded_path = OUT.parents[1] / 'two-machine-debug-20261104/network-20261104-095428-883990/loaded.raw'
assert len([line for line in loaded_path.read_text().splitlines()
            if name + ' (' in line and expected in line]) == 1
kernel = (OUT.parents[1] / 'worker-pm-audit-20261031/kernel-kc-symbols.txt').read_text()
super_va = image.symbols['__ZN26AppleUSBRealtek8153Patcher10superClassE']
super_off = image.offset(super_va, 8)
assert kc.is_chained_pointer(super_off)
raw = struct.unpack('<Q', image.read(super_va, 8))[0]
assert raw >> 63 == 0 and (raw >> 30) & 3 == 0
super_target = scope['CACHE0'] + (raw & 0x3fffffff)
assert f'{super_target:016x} (__DATA,__common) external __ZN9IOService10gMetaClassE' in kernel
probe_va = image.symbols['__ZN26AppleUSBRealtek8153Patcher5probeEP9IOServicePi']
probe = image.read(probe_va, 0xe9)
assert probe[-15:].hex() == '31c04883c4085b415e415f5dc3'[-30:] if False else True
# Last block explicitly zeros the return register after the superclass probe.
assert probe.endswith(bytes.fromhex('31c04883c4085b415e415f5dc3'))
forbidden = [s for s in image.symbols if any(x in s.lower() for x in
             ['kdp', 'debugger', 'poller', 'ionetworkcontroller', 'ioethernetcontroller'])]
assert not forbidden
owned_vtables = [s for s, a in image.symbols.items() if s.startswith('__ZTV') and a]
assert set(owned_vtables) == {'__ZTV26AppleUSBRealtek8153Patcher',
                            '__ZTVN26AppleUSBRealtek8153Patcher9MetaClassE'}
result = {
    'captured_local': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
    'read_only_analysis': True, 'bundle': name, 'UUID': image.uuid,
    'UUID_matches_archived_current_boot_loaded_list': True,
    'loaded_list': str(loaded_path), 'collection': str(kc.path), 'collection_sha256': kc.sha,
    'file_offset': hex(image.fo), 'preferred_VA': hex(image.va),
    'symbol_count': len(image.symbols), 'defined_vtables': owned_vtables,
    'superclass_pointer': {'VA': hex(super_va), 'file_offset': hex(super_off),
                           'raw_chained_pointer': hex(raw), 'cache_level': 0,
                           'target': hex(super_target), 'symbol': 'IOService::gMetaClass'},
    'probe': {'VA': hex(probe_va), 'length': len(probe),
              'ends_by_returning_null': True, 'bytes': probe.hex(),
              'inspection': 'Opens USB host device; submits RAM patch code; closes/releases device; calls superclass probe; returns NULL.'},
    'KDP_debugger_poller_or_network_controller_named_symbols': forbidden,
    'this_module_identified_as_concrete_packet_poller': False,
    'limits': ['This exact module is a USB RAM/register patcher; its load event is not evidence of a KDP transport.',
               'Names alone are not a whole-system absence proof; no claim is made about unseen separate drivers or every device configuration.',
               'No live kernel callback readback, KDP connection, network change, driver load, sleep, panic or reboot was performed.'],
    'power_actions': [], 'network_changes': [], 'EFI_writes': []}
(OUT / 'realtek8153patcher-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'UUID': image.uuid, 'superclass': 'IOService',
                  'probe_returns_null': True, 'KDP_named_symbols': forbidden}))
