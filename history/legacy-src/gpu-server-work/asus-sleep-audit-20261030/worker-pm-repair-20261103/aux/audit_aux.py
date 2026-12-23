"""Offline AUX ABI/ownership audit of exact B366 + B96A images; never touches EFI."""
from pathlib import Path
import hashlib
import importlib.util
import json
import re
import subprocess
import sys

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
WORK = AUDIT.parent
spec = importlib.util.spec_from_file_location('macho_read', AUDIT/'aux-vdd-contract-audit-20261102/macho_read.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
fb = mod.Image(WORK/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer', 'B96A8448-9D17-3F78-B76D-15A0B359A9A0')
ng = mod.Image(AUDIT/'full-sleep-zero-v1/review-package/rollback/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen', 'B3665127-95AA-3C4A-8E14-FA46D01A8263')
source = AUDIT/'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'

def disassemble(img):
    return subprocess.check_output(['/usr/bin/objdump', '--disassemble', str(img.path)], text=True)

def split_functions(text):
    out = {}
    current = None
    for line in text.splitlines():
        m = re.match(r'^([0-9a-f]+) <([^>]+)>:', line)
        if m:
            current = m.group(2)
            out[current] = {'start': int(m.group(1), 16), 'lines': [line]}
        elif current:
            out[current]['lines'].append(line)
    return out

fns = split_functions(disassemble(fb))
ngfns = split_functions(disassemble(ng))
field_refs = []
for name, fn in fns.items():
    for idx, line in enumerate(fn['lines']):
        if re.search(r'\b0x(?:c40|e62|d60)\(', line):
            field_refs.append({'function': name, 'function_start': hex(fn['start']), 'instruction': line.strip(),
                               'context': fn['lines'][max(0, idx-4):idx+5]})
(HERE/'native-field-references.json').write_text(json.dumps(field_refs, indent=2)+'\n')
selected = [
    '__ZN14AppleIntelPort11getDDCBlockEjPhb',
    '__ZN21AppleIntelFramebuffer14getAttributeExtEjjPm',
    '__ZN24AppleIntelBaseController15enableVDDForAuxEP14AppleIntelPort',
    '__ZN24AppleIntelBaseController16disableVDDForAuxEv',
    '__ZN24AppleIntelBaseController5startEP9IOService',
    '__ZN24AppleIntelBaseController4stopEP9IOService',
    '__ZN14AppleIntelPort14getBuiltInPortEv',
    '__ZN31AppleIntelRegisterAccessManager4initEPVj',
]
for name, fn in fns.items():
    if fn['start'] <= 0x42e56 and (not any(x['start'] > fn['start'] and x['start'] <= 0x42e56 for x in fns.values())):
        selected.append(name)
for name in set(selected):
    if name in fns:
        (HERE/('native-'+hex(fns[name]['start'])[2:]+'.asm')).write_text('\n'.join(fns[name]['lines'])+'\n')

for name in ['__ZN6NGreen10adlpDcExitEPKc', '__ZN5Gen1119v60GpuHealthMonitorEPvS0_',
             '__ZN5Gen1116hwRegsNeedUpdateEPN10AppleIntel24AppleIntelBaseControllerEPNS0_21AppleIntelFramebufferEPNS0_21AppleIntelDisplayPathEPNS0_10CRTCParamsEPK29IODetailedTimingInformationV2PNS0_12SCALERPARAMSE']:
    assert name in ngfns, name
    (HERE/('baseline-'+hex(ngfns[name]['start'])[2:]+'.asm')).write_text('\n'.join(ngfns[name]['lines'])+'\n')

checks = []
def exact(img, va, expected, meaning):
    actual = img.read(va, len(bytes.fromhex(expected)))
    assert actual.hex() == expected, (hex(va), actual.hex())
    checks.append({'image_uuid': img.uuid, 'va': hex(va), 'bytes': expected, 'meaning': meaning, 'passed': True})

exact(ng, 0x16aa0, '554889e55dc3', 'Actual enableVDDForAux target leaves EAX unchanged')
checks.append(fb.call(0x2e297, 0x76db6))
exact(fb, 0x2e29c, '3dd60200e0', 'DDC checks timeout')
exact(fb, 0x2e35b, '4189c7', 'DDC preserves enable status in R15D')
exact(fb, 0x2e37f, '4585ff7562', 'DDC skips native disable unless enable returned zero')
checks.append(fb.call(0x2e3e1, 0x77072))
checks.append(fb.call(0x42e56, 0x76db6))
exact(fb, 0x42e5b, '3dd60200e0', 'Second caller checks timeout')
exact(fb, 0x42f56, '4189c7', 'getOnlineInfo preserves enable status in R15D')
exact(fb, 0x431b6, '4585ff0f858cf8ffff', 'getOnlineInfo skips native disable unless enable returned zero')
checks.append(fb.call(0x431cd, 0x77072))
exact(fb, 0x5b03e, '498985400c0000', 'start stores newly allocated register access manager at controller+C40')
checks.append(fb.call(0x5bd94, 0x25d0a))
exact(fb, 0x5bdab, '410f9585620e0000', 'start records existence of built-in port at controller+E62')
exact(fb, 0x5be13, '4d89a4dd600d0000', 'start stores framebuffer objects in controller+D60 indexed array')
checks.append(ng.call(0x1c4b2, 0x331b0))
checks.append(ng.call(0x36f90, 0x331b0))
exact(fb, 0x2e28a, '488d0547471900', 'Native first call site has low bits of gController address in EAX before installed route')
exact(fb, 0x42b9a, '488b8540ffffff488b8048050000', 'Native second call site derives RAX from port config pointer before installed route')
exact(fb, 0x42c00, '0f843e020000', 'Second caller jumps directly to 42e44 without rewriting RAX')
exact(fb, 0x5b010, '4d89a5700c0000', 'start stores IOMemoryMap in controller+C70')
exact(fb, 0x5b024, '498985b0090000', 'start stores mapping virtual address in controller+9B0')
exact(fb, 0x8d1d0, '48897750', 'register access manager stores supplied raw mapping address at +50')
exact(fb, 0x61a51, '498bbf700c0000', 'stop loads controller+C70 mapping before release')
exact(fb, 0x61a67, 'ff5028', 'stop invokes mapping release slot')
exact(fb, 0x61a6a, '49c787700c000000000000', 'stop clears mapping field C70')
assert ng.data.count(b'__ZN24AppleIntelBaseController15enableVDDForAuxEP14AppleIntelPort\0') == 1
assert ng.data.count(b'__ZN24AppleIntelBaseController16disableVDDForAuxEv\0') == 0

statuses = {'success': 0, 'timeout': 0xe00002d6, 'native_no_acquire_aborted': 0xe00002eb,
            'unsupported': 0xe00002c7, 'not_ready': 0xe00002d8, 'no_power': 0xe00002e3}
status_paths = []
for label, status in statuses.items():
    status_paths.append({'status_name': label, 'status': hex(status),
                         'caller_rejects_before_DDC': status == statuses['timeout'],
                         'caller_enters_DDC': status != statuses['timeout'],
                         'caller_calls_native_disable_after_DDC': status == 0,
                         'applies_to': ['getDDCBlock', 'getOnlineInfo']})
(HERE/'caller-status-matrix.json').write_text(json.dumps(status_paths, indent=2)+'\n')
direct_refs = []
for name, fn in fns.items():
    for line in fn['lines']:
        if re.search(r'\b(?:callq|jmp)\s+0x(?:76db6|77072)\b', line):
            direct_refs.append({'function': name, 'instruction': line.strip()})
(HERE/'native-vdd-direct-references.json').write_text(json.dumps(direct_refs, indent=2)+'\n')

model_build = subprocess.run(['/usr/bin/clang++', '-std=c++17', '-O1', '-g', '-fsanitize=address,undefined',
                              str(HERE/'return-policy-model.cpp'), '-o', str(HERE/'return-policy-model')], text=True, capture_output=True)
(HERE/'model-build.log').write_text(model_build.stdout+model_build.stderr)
assert model_build.returncode == 0
model_run = subprocess.run([str(HERE/'return-policy-model')], text=True, capture_output=True)
assert model_run.returncode == 0, model_run.stderr
model_result = json.loads(model_run.stdout)
(HERE/'model-result.json').write_text(json.dumps(model_result, indent=2)+'\n')

source_lines = source.read_text().splitlines()
sources = []
for lineno, line in enumerate(source_lines, 1):
    if 'adlpDcExit(' in line or 'enableVDDForAux' in line or 'disableVDDForAux' in line:
        sources.append({'line': lineno, 'text': line.strip()})
result = {'scope': 'offline-exact-images-and-source', 'source': str(source),
          'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
          'framebuffer_uuid': fb.uuid, 'framebuffer_sha256': hashlib.sha256(fb.data).hexdigest(),
          'NG_uuid': ng.uuid, 'NG_sha256': hashlib.sha256(ng.data).hexdigest(),
          'exact_checks': checks, 'field_reference_count': len(field_refs), 'source_sites': sources,
          'field_references_are_candidates_requiring_controller_identity_analysis': True,
          'native_enable_route_string_count_in_B366': 1, 'native_disable_route_string_count_in_B366': 0,
          'constant_unsupported_is_rejection': False,
          'host_model': model_result,
          'EFI_writes': [], 'power_actions': [], 'main_source_edits': [], 'installable_candidate': False}
(HERE/'verification.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({'checks_passed': len(checks), 'field_references': len(field_refs), 'written_to': str(HERE)}))
