import subprocess as sp,json,re,hashlib,difflib,shutil,tempfile
from pathlib import Path
from collections import Counter
old=next(Path('..').glob('229-*/stage2-kernel'))
new=Path('.')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sources(p):return {f.name:sha(f) for f in sorted(p.iterdir()) if f.is_file()}
def check(root,label):
    d=root/'candidate-build'
    k=next(d.glob('*.kext'))
    exe=k/'Contents/MacOS/NootedGreen'
    r=json.loads((d/'result.json').read_text())
    assert sha(exe)==r['sha256']
    if label=='v26':assert r['sha256']=='81bf75a32f2f69e886355bf868c3784207341b68f0ec084e25185d4c9732131f'
    uid=sp.check_output(['dwarfdump','--uuid',exe],text=True).split()[1]
    assert uid==r['module_uuid']
    sp.run(['codesign','--verify','--strict','--deep',k],check=True)
    sp.run(['plutil','-lint',k/'Contents/Info.plist'],check=True)
    for stage in ['before','compiled','after']:
        assert sources(root/'source')==json.loads((d/f'source-manifest-{stage}.json').read_text())
    symbols=sorted(sp.check_output(['nm','-uj',exe],text=True).splitlines())
    warn=[]
    for x in json.loads((d/'log.json').read_text()):
        assert x['returncode']==0
        for l in x['stderr'].splitlines():
            if 'warning:' in l:
                warn.append(re.sub(r':\d+:\d+: warning:',': warning:',l.split('/')[-1] if '/' not in l.split('warning:')[1] else l.split('warning:')[0].split('/')[-1]+'warning:'+l.split('warning:')[1]))
    assert len(warn)==r['warning_count']
    for key,data in [('imports',symbols),('warnings',sorted(warn))]:
        Path(f'evidence/{label}-{key}.txt').write_text('\n'.join(data)+'\n')
    print(label,'PASS UUID',uid,'sha256',sha(exe),'signature, plist, manifests, warnings',len(warn),'undefined',len(symbols))
    return Counter(warn),symbols
a,b=check(old,'v26')
first=next(Path('..').glob('230-*'))
parent=next(Path('..').glob('231-*'))
e,f=check(first,'ccs1')
g,h=check(parent,'ccs2')
assert a==g and b==h
assert json.loads((parent/'candidate-build/result.json').read_text())['sha256']=='883d9291bf45283f535b30db9c98e05df86c3c68a25349c0abaa4201b67838ad'
c,d=check(new,'ccs3')
assert a==e and b==f and len(b)==411 and sum(c.values())==284
assert json.loads((first/'candidate-build/result.json').read_text())['sha256']=='ef23ae9daf05e3896be4639b7a8ea426589f02574973274afdd87dc335040139'
assert a==c and b==d and len(b)==411,(a-c,c-a,set(b)^set(d))
print('PASS identical warning multiset (file + diagnostic, excluding path and line/column), identical undefined symbol multiset')
files=set(sources(parent/'source'))|set(sources(new/'source'))
diff=[]
for name in sorted(files):
    p=parent/'source'/name;q=new/'source'/name
    if p.exists() and p.read_bytes()==q.read_bytes():continue
    print('changed',name)
    diff.extend(difflib.unified_diff(p.read_text().splitlines(True) if p.exists() else [],q.read_text().splitlines(True),'a/'+name if p.exists() else '/dev/null','b/'+name))
Path('ccs3.patch').write_text(''.join(diff))
with tempfile.TemporaryDirectory(dir='tmp') as td:
    copy=Path(td)/'source'
    shutil.copytree(parent/'source',copy)
    sp.run(['patch','-p1','-i',str(Path('ccs3.patch').resolve())],cwd=copy,check=True)
    assert sources(copy)==sources(new/'source')
print('PASS exact source reconstruction',len(files))
assert (old.parent/'tests/kernel_v26_tests.log').read_bytes()==Path('tests/kernel_v26_tests.log').read_bytes()
assert len(Path('tests/kernel_v26_tests.log').read_text().splitlines())==16
s=Path('evidence/new.log').read_text()
assert s.count('PASS unit:')==s.count('PASS actual resolveTimeout')==2 and 'error:' not in s
print('PASS original 16 results identical; new 4 results passed')

o=Path('evidence/order.log').read_text()
assert o.count('PASS native table')==2 and o.count('case ')==36 and 'error:' not in o
assert o.count('case 0 events=LWCR stage=5')==2
assert b'ui-timeout-v9bf3-ccs3' in next(Path('candidate-build').glob('*.kext/Contents/MacOS/NootedGreen')).read_bytes()
print('PASS both modes, 18 wrapper scenarios, 64 table mutations, completion filters')
for name in ('O2','ASAN_UBSAN'):
    assert Path('evidence/boundary-'+name+'.log').read_text().startswith('PASS 36864')
print('PASS boundary and contention both modes')

r=Path('evidence/pending.log').read_text()
assert r.count('outer tests=128 valid_replayed=12 changed_replayed=52')==2
assert r.count('outer tests=128 valid_replayed=12 changed_replayed=0')==2
assert r.count('sibling loss: 4/4 manual')==r.count('sibling loss: 0/4 manual')==2
assert r.count('PASS fault reads=')==2
assert not any(x in r for x in ('runtime error:', 'ERROR:', 'Assertion failed'))
print('PASS CCS2 vs CCS3 manual replay, identity, HWS and read faults')
with tempfile.TemporaryDirectory(dir='tmp') as td:
    copy=Path(td)/'source'
    shutil.copytree(old/'source',copy)
    for base,patch in [(first,'ccs1.patch'),(parent,'ccs2.patch'),(new,'ccs3.patch')]:
        sp.run(['patch','-s','-p1','-i',str((base/patch).resolve())],cwd=copy,check=True)
        assert sources(copy)==sources(base/'source')
    print('PASS exact reconstruction v26 -> CCS1 -> CCS2 -> CCS3')
assert r.count('transient EL1 accepted=0/30')==2
