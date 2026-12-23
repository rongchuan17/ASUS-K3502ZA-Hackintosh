from pathlib import Path
import json,hashlib,subprocess as sp,collections,difflib,tempfile,shutil
w=Path(__file__).resolve().parents[1]
prev=next(w.parent.glob('52-*/候选/kernel-v9bf2-csb2'))
here=w/"候选/kernel-v9bf2-csb3"
old=prev/'candidate-build'
new=here/'candidate-build'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(d):return {str(f.relative_to(d)):sha(f) for f in d.rglob('*') if f.is_file()}
def parse(p):return json.loads(p.read_text())
def warnings(b):
 return collections.Counter(t.split('warning: ')[1] for r in parse(b/'log.json') for t in r['stderr'].splitlines() if 'warning: ' in t)
assert warnings(old)==warnings(new)
print('Warnings identical by message and multiplicity',sum(warnings(new).values()))
a=manifest(prev/'source');b=manifest(here/'source')
for stage in ('before','compiled','after'):
 assert parse(new/f'source-manifest-{stage}.json')==b
assert a==parse(old/'source-manifest-after.json')
patch=here/'csb2-to-csb3.diff'
diff=[]
for f in sorted(b):
 if a.get(f)==b[f]:continue
 print('changed' if f in a else 'added',f)
 diff.extend(difflib.unified_diff((prev/'source'/f).read_text().splitlines(True) if f in a else [],(here/'source'/f).read_text().splitlines(True),'a/'+f if f in a else '/dev/null','b/'+f))
if patch.exists():assert patch.read_text()==''.join(diff)
else:patch.write_text(''.join(diff))
with tempfile.TemporaryDirectory() as td:
 d=Path(td)/'source'
 shutil.copytree(prev/'source',d)
 for reverse,expected in ((False,b),(True,a)):
  sp.run(['/usr/bin/patch','-s','-p1','-F','0',*(['-R'] if reverse else []),'-i',str(patch)],cwd=d,check=True)
  assert manifest(d)==expected,(set(manifest(d))^set(expected))
  print('Reverse' if reverse else 'Forward','exact source tree',len(expected))
k=next(new.glob('*.kext'));binary=k/'Contents/MacOS/NootedGreen'
sp.run(['/usr/bin/codesign','--verify','--deep','--strict',str(k)],check=True)
r=parse(new/'result.json')
assert r['sha256']==sha(binary) and r['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',binary],text=True)
assert all(s in binary.read_bytes() for s in (b'v9bf2-csb3-sync',b"xe-csb3-same-to-wait",b"xe-rec-pend-identity-skips",b"xe-stranded-notify-missing",b"asus-rcs-peer-v1",b'asus-cross-wait-33-v1',b'xe-bcs-csb2-attempts',b'xe-rcs-csb1-attempted',b'xe-rcs-csb1-rejected'))
print('Signature, markers, hash and UUID OK',r['module_uuid'],sha(binary))
i=(w/'证据/identity.txt').read_text()
assert i.count('BA3AA1C0-FE6B-33B3-9D85-73F848394E3D')==1
assert r['module_uuid'] not in i and "3AEE3F1E-4F2F-3C7C-8DD5-523DC3D61084" in i and '0536DF00-484A-43CA-A407-11918B4C1502' in i
assert '7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557' in i
print('Live session baseline unchanged at identity capture')
