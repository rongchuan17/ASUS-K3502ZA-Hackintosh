"""Verify the complete review build and preserved source payloads. No installation."""
from pathlib import Path
from collections import Counter
import difflib
import hashlib
import json
import re
import struct
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'fb-timing-divguard-v1/project/src/NootedGreen'
REVIEW = HERE / 'project/src/NootedGreen'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def files(p):
    return {str(f.relative_to(p)): sha(f) for f in p.rglob('*') if f.is_file()}


def sections(path):
    data = path.read_bytes(); off = 32; result = {}
    assert struct.unpack_from('<I', data)[0] == 0xfeedfacf
    for _ in range(struct.unpack_from('<I', data, 16)[0]):
        cmd, size = struct.unpack_from('<II', data, off)
        if cmd == 0x19:
            for j in range(struct.unpack_from('<I', data, off+64)[0]):
                at = off+72+j*80
                sect = data[at:at+16].split(b'\0')[0].decode()
                seg = data[at+16:at+32].split(b'\0')[0].decode()
                address, length, fileoff = struct.unpack_from('<QQI', data, at+32)
                if fileoff and seg != '__DWARF': result[seg+','+sect] = data[fileoff:fileoff+length]
        off += size
    return result


old = files(BASE); new = files(REVIEW)
added = sorted(set(new)-set(old))
changed = sorted(k for k in old if new.get(k) != old[k])
assert added == ['KernelThreadCallRuntime.hpp', 'PeriodicThreadCall.hpp']
assert changed == ['kern_gen11.cpp']
assert new['PeriodicThreadCall.hpp'] == sha(HERE/'PeriodicThreadCall.hpp')
assert new['KernelThreadCallRuntime.hpp'] == sha(HERE/'KernelThreadCallRuntime.hpp')
source = (REVIEW/'kern_gen11.cpp').read_text(); baseline_source = (BASE/'kern_gen11.cpp').read_text()
start = '\t// V116: Re-enforce GGTT[0]'
base_payload = baseline_source.split(start,1)[1].split('\t// V74: Re-arm FOREVER',1)[0]
new_payload = source.split(start,1)[1].split('\t// The single owner handles rearm',1)[0]
assert base_payload == new_payload
assert 'if (!owner.enabled()) return true;' in source
assert 'gFwIdleTimer.resume(5000)' in source and '}, 100);' in source
assert 'return !gFbtDone && gFbtTries < 6000;' in source

original = HERE.parent/'fb-timing-divguard-v1/candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert sha(original) == '337031076c473095ec8ad4efd925a3bc43274423ef8023c3263c379ed858798c'
rebuilt = HERE/'baseline-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
a, b = sections(original), sections(rebuilt)
same = {k: a[k] == b.get(k) for k in a}
assert same['__TEXT,__text'] and same['__TEXT,__cstring']
assert all(v for k,v in same.items() if k != '__TEXT,__const')
assert a['__TEXT,__const'].count(b'2026-10-31') == 1
assert a['__TEXT,__const'].replace(b'2026-10-31', b'2026-11-02') == b['__TEXT,__const']

def warnings(path):
    c = Counter()
    for row in json.loads(path.read_text()):
        for line in row['stderr'].splitlines():
            if ': warning:' in line:
                c[line.split(': warning:',1)[1].strip()] += 1
    return c

base_warnings = warnings(HERE/'baseline-build/log.json')
build_warnings = warnings(HERE/'candidate-build/log.json')
new_warning_messages = dict(build_warnings-base_warnings)
assert not new_warning_messages
native_imports = json.loads((HERE.parent/'worker-timer-lifecycle-20261102/adapter-imports.json').read_text())
imports = sorted(s.split()[-1] for s in (HERE/'kernel-owner-imports.txt').read_text().splitlines() if s.strip())
assert imports == native_imports['all_adapter_undefined_symbols']
assert native_imports['all_match_exact_native_kernel_export']
for kind in ('asan','tsan'):
    x = json.loads((HERE/(kind+'-result.json')).read_text())
    assert x['scenarios'] == 13 and x['pause_resume_cycles'] == 300 and x['all_passed']
result = json.loads((HERE/'candidate-build/result.json').read_text())
binary = HERE/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert sha(binary) == result['sha256']
assert result['installable'] is False and result['PM_binding_enabled'] is False
for path in ['candidate-build/log.json','candidate-build/final-rebuild-log.json']:
    assert all(row['returncode'] == 0 for row in json.loads((HERE/path).read_text()))
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(binary.parents[2])],check=True,capture_output=True)
proof = {'source_added': added, 'source_changed': changed,
         'source_sha256': new, 'GGTT_payload_byte_identical': True,
         'baseline_code_sections_identical': same,
         'baseline_const_only_build_date_changed': True,
         'baseline_warning_count': sum(base_warnings.values()),
         'review_initial_build_warning_count': sum(build_warnings.values()),
         'new_warning_messages': new_warning_messages,
         'kernel_owner_imports': imports, 'imports_match_prior_exact_kernel_export_checks': True,
         'full_kext_linked_and_signature_verified': True, 'review_build': result,
         'asan': json.loads((HERE/'asan-result.json').read_text()),
         'tsan': json.loads((HERE/'tsan-result.json').read_text()),
         'PM_binding_enabled': False, 'teardown_bound': False, 'hardware_ready_qualified': False,
         'installed': False, 'installable': False, 'sleep_fixed': False, 'power_actions': [], 'EFI_writes': []}
(HERE/'build-verification.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
(HERE/'source.diff').write_text(''.join(difflib.unified_diff(baseline_source.splitlines(True),source.splitlines(True),fromfile='B366/kern_gen11.cpp',tofile='review/kern_gen11.cpp')))
print(json.dumps({'full_kext_linked':True,'source_changed':changed,'source_added':added,
                  'GGTT_payload_preserved':True,'new_warning_messages':new_warning_messages,
                  'asan_scenarios':13,'tsan_scenarios':13,'installable':False},ensure_ascii=False))
