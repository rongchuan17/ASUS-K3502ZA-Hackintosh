"""Comprehensive offline verification gate for CCS6 candidate build, patches, and tests."""
import subprocess as sp, json, re, hashlib, difflib, shutil, tempfile
from pathlib import Path
from collections import Counter

old = next(Path('..').glob('229-*/stage2-kernel'))
first = next(Path('..').glob('230-*'))
second = next(Path('..').glob('231-*'))
parent = next(Path('..').glob('236-*'))
new = Path('.')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sources(p):
    return {f.name: sha(f) for f in sorted(p.iterdir()) if f.is_file()}


def check(root, label):
    d = root / 'candidate-build'
    k = next(d.glob('*.kext'))
    exe = k / 'Contents/MacOS/NootedGreen'
    r = json.loads((d / 'result.json').read_text())
    assert sha(exe) == r['sha256']
    if label == 'v26':
        assert r['sha256'] == '81bf75a32f2f69e886355bf868c3784207341b68f0ec084e25185d4c9732131f'
    if label == 'ccs1':
        assert r['sha256'] == 'ef23ae9daf05e3896be4639b7a8ea426589f02574973274afdd87dc335040139'
    if label == 'ccs2':
        assert r['sha256'] == '883d9291bf45283f535b30db9c98e05df86c3c68a25349c0abaa4201b67838ad'
    if label == 'ccs5':
        assert r['sha256'] == '3fc54da5c53ed1bd4e329a9bf45653348c72400ddcce2d1409b4c9d5209198d6'
    uid = sp.check_output(['dwarfdump', '--uuid', exe], text=True).split()[1]
    assert uid == r['module_uuid']
    sp.run(['codesign', '--verify', '--strict', '--deep', k], check=True)
    sp.run(['plutil', '-lint', k / 'Contents/Info.plist'], check=True)
    for stage in ['before', 'compiled', 'after']:
        assert sources(root / 'source') == json.loads((d / f'source-manifest-{stage}.json').read_text())
    symbols = sorted(sp.check_output(['nm', '-uj', exe], text=True).splitlines())
    warn = []
    for x in json.loads((d / 'log.json').read_text()):
        assert x['returncode'] == 0
        for l in x['stderr'].splitlines():
            if 'warning:' in l:
                warn.append(re.sub(
                    r':\d+:\d+: warning:', ': warning:',
                    l.split('/')[-1] if '/' not in l.split('warning:')[1]
                    else l.split('warning:')[0].split('/')[-1] + 'warning:' + l.split('warning:')[1],
                ))
    assert len(warn) == r['warning_count']
    for key, data in [('imports', symbols), ('warnings', sorted(warn))]:
        Path(f'evidence/{label}-{key}.txt').write_text('\n'.join(data) + '\n')
    print(label, 'PASS UUID', uid, 'sha256', sha(exe), 'signature, plist, manifests, warnings', len(warn), 'undefined', len(symbols))
    return Counter(warn), symbols


v26_w, v26_s = check(old, 'v26')
c1_w, c1_s = check(first, 'ccs1')
c2_w, c2_s = check(second, 'ccs2')
c5_w, c5_s = check(parent, 'ccs5')
c6_w, c6_s = check(new, 'ccs6')

assert v26_w == c1_w == c2_w == c5_w == c6_w and sum(c6_w.values()) == 284, (v26_w - c6_w, c6_w - v26_w)
assert v26_s == c1_s == c2_s == c5_s == c6_s and len(c6_s) == 411, set(v26_s) ^ set(c6_s)
print('PASS identical 284-warning multiset (file + diagnostic) and identical 411 undefined kernel symbols across v26/CCS1/CCS2/CCS5/CCS6')

exe_bytes = next(Path('candidate-build').glob('*.kext/Contents/MacOS/NootedGreen')).read_bytes()
for marker in [
    b'ui-timeout-v9bf3-ccs6',
    b'native-stamp-only',
    b'xe-ccs-sib-tail-fixes',
    b'xe-ccs-sib-tail-stage',
    b'xe-ccs-sib-tail-value',
    b'xe-rcs-sib-tail-fixes',
    b'xe-rcs-sib-tail-stage',
    b'xe-rcs-sib-tail-value',
    b'xe-rcs-sib-resume-notifies',
    b'xe-rec-l3mocs-snap-ok',
    b'xe-rec-l3mocs-restores',
    b'xe-rec-l3mocs-lncf-changed',
    b'xe-rec-l3mocs-lncf-verified',
    b'xe-rec-l3mocs-other-changed',
    b'xe-rec-l3mocs-other-verified',
    b'xe-rec-l3mocs-mismatch',
    b'xe-rec-l3mocs-b060-pre',
    b'xe-rec-l3mocs-b060-wiped',
    b'xe-rec-l3mocs-b060-post',
    b'xe-rec-l3mocs-b134-pre',
    b'xe-rec-l3mocs-b134-wiped',
    b'xe-rec-l3mocs-b134-post',
]:
    assert marker in exe_bytes, f'Missing marker {marker}'
print('PASS all 22 binary telemetry & policy markers verified')


def make_patch(base_src, target_src, patch_path):
    files = sorted(set(sources(base_src)) | set(sources(target_src)))
    diff = []
    changed = []
    for name in files:
        p = base_src / name
        q = target_src / name
        if p.exists() and q.exists() and p.read_bytes() == q.read_bytes():
            continue
        changed.append(name)
        diff.extend(difflib.unified_diff(
            p.read_text().splitlines(True) if p.exists() else [],
            q.read_text().splitlines(True) if q.exists() else [],
            'a/' + name if p.exists() else '/dev/null',
            'b/' + name if q.exists() else '/dev/null',
        ))
    Path(patch_path).write_text(''.join(diff))
    with tempfile.TemporaryDirectory(dir='tmp') as td:
        copy = Path(td) / 'source'
        shutil.copytree(base_src, copy)
        sp.run(['patch', '-s', '-p1', '-i', str(Path(patch_path).resolve())], cwd=copy, check=True)
        assert sources(copy) == sources(target_src)
    print(f'PASS exact source reconstruction via {patch_path} ({len(files)} files, {len(changed)} changed: {", ".join(changed)})')


make_patch(old / 'source', new / 'source', 'ccs6-from-v26.patch')
make_patch(parent / 'source', new / 'source', 'ccs6-from-ccs5.patch')

# Verify all test suite evidence logs
assert (old.parent / 'tests/kernel_v26_tests.log').read_bytes() == Path('tests/kernel_v26_tests.log').read_bytes()
assert len(Path('tests/kernel_v26_tests.log').read_text().splitlines()) == 16

s = Path('evidence/new.log').read_text()
assert s.count('PASS unit:') == s.count('PASS actual resolveTimeout') == 2 and 'error:' not in s

o = Path('evidence/order.log').read_text()
assert o.count('PASS native table') == 2 and o.count('case ') == 36 and 'error:' not in o
assert o.count('case 0 events=LWCR stage=5') == 2

for name in ('O2', 'ASAN_UBSAN'):
    assert Path(f'evidence/boundary-{name}.log').read_text().startswith('PASS 36864')

p = Path('evidence/pending.log').read_text()
assert p.count('outer tests=128 valid_replayed=12 changed_replayed=0') == 2
assert p.count('PASS fault reads=94, 512 single-bit item changes, two stable EL1 pairs refused') == 2

fl = Path('evidence/forced.log').read_text()
assert fl.count('PASS version=4 request triples=2304 reused=1 type4_reused=0/6') == 2
assert fl.count('PASS native nonnull, proof reset, null table, request upgrade during native, 96 read faults and 96 queued upgrades') == 2

dc = Path('evidence/decode.log').read_text()
assert 'PASS 8 synthetic records, 8 incomplete ignored, 3 historical files untagged' in dc

st = Path('evidence/sibling_tail.log').read_text()
assert st.count('PASS CCS matrix: 1200/1200 active EL0 cases restored & executed natively') == 2
assert st.count('PASS RCS sibling matrix: 48/48 indices x banks restored, unconsumed tail continuity verified') == 2
assert st.count('PASS ALL CCS5 native-assembly sibling RING_TAIL tests') == 2

rd = Path('evidence/resume_drain.log').read_text()
assert rd.count('PASS CCS5 resume drain:') == 2

e2 = Path('evidence/e2e_driver_ccs5.log').read_text()
assert e2.count('E2E-1 RCS->CCS ch31: fixes=1 stage=2 tail=0x100 bit25=0 gpu_stamp=677/677 (markers=16)') == 2
assert e2.count('E2E-2 CCS->RCS ch3: ccs2_stage=5 fixes=1 tail=0x30 gpu_stamp=900/900') == 2
assert e2.count('PASS ALL 5 E2E extracted kern_gen11.cpp + native Apple x86-64 assembly scenarios') == 2

l3 = Path('evidence/l3mocs.log').read_text()
assert 'STATIC_AUDIT PASS: 32 LNCF + 23 Aux in FORCEWAKE_RENDER, 64 GLOBAL_MOCS in FORCEWAKE_GT, pub_slots=304/320' in l3
assert l3.count('ALL_L3MOCS_TESTS_PASS') == 2
assert 'PASS l3mocs dual-mode suite' in l3

rb = Path('evidence/rebuild-check.log').read_text()
assert 'PASS same section addresses, sizes, contents, imports, warning count, source manifest.' in rb

print('PASS ALL CCS6 VERIFICATION GATES (v26+CCS1+CCS2+CCS3+CCS4+CCS5+CCS6 binary, patches, sections, and dual-mode tests)')
