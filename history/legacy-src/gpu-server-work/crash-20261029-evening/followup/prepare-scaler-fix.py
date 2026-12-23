from pathlib import Path
import shutil,subprocess,hashlib,json,struct
here=Path(__file__).resolve().parent;live=Path('/Library/GPUBundles/AppleIntelTGLGraphicsVADriver.bundle');candidate=here/'candidate'/live.name;backup=here/'backup'/live.name
assert not candidate.exists()
if backup.exists():shutil.rmtree(backup)
def manifest(p):return {str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file()}
binrel=Path('Contents/MacOS/AppleIntelTGLGraphicsVADriver');original=(live/binrel).read_bytes();assert hashlib.sha256(original).hexdigest()=='6291f574afa064ed2dd56f6787cd92bcf79750b16cc13ef6d07a49e599934dff'
def copy_bytes(src,dst):
 dst.mkdir(parents=True)
 for f in sorted(src.rglob('*')):
  d=dst/f.relative_to(src)
  assert not f.is_symlink()
  if f.is_dir():d.mkdir(exist_ok=True)
  else:d.write_bytes(f.read_bytes());d.chmod(0o755 if 'MacOS' in f.parts else 0o644)
copy_bytes(live,backup);copy_bytes(live,candidate)
script=here.parent.parent/'asus-upgrade-latest/macos/vadriver/encode-experimental/patch_noscaler.py'
subprocess.run(['/usr/bin/python3',str(script),str(candidate/binrel)],check=True)
patched=(candidate/binrel).read_bytes();diff=[i for i,(a,b) in enumerate(zip(original,patched)) if a!=b]
allowed={e+j for e in [0x787a30,0x78cdf0,0x78fc00] for j in range(8,16)}
assert len(original)==len(patched) and diff and set(diff)<=allowed
for e,new in [(0x787a30,0x80000004),(0x78cdf0,0x80000005),(0x78fc00,0x80000006)]:assert struct.unpack_from('<IIQ',patched,e)==(2,0,new)
# 本次不改CPU执行代码、解码节点、VPHAL表大小或空指针处理。
subprocess.run(['/usr/bin/codesign','--force','--sign','-',str(candidate)],check=True)
subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(candidate)],check=True)
protected=[Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle'),Path('/Library/GPUBundles/AppleIntelGraphicsShared.bundle'),Path('/Library/Extensions'),Path('/Volumes/OC/EFI')]
plan={'target':str(live),'candidate':str(candidate),'backup':str(backup),'before':manifest(backup),'after':manifest(candidate),'protected':{str(p):manifest(p) for p in protected if p.exists()},'data_offsets_changed_before_signing':[hex(i) for i in diff],'kernel_uuid_unchanged':'94A631E2-9A8F-38D7-893B-EF4DFEAC6C64','purpose':'隐藏三个失效VPHAL缩放能力项，避免选择已知err11路径；不修改解码策略和GPU代码','runtime_verified':False}
(here/'scaler-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2));print(json.dumps({'modified_data_bytes':len(diff),'candidate_binary_sha256':hashlib.sha256((candidate/binrel).read_bytes()).hexdigest()},indent=2))
