from pathlib import Path
import json,shutil,hashlib,subprocess,struct
here=Path(__file__).resolve().parent;live=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle');backup=here/'backup'/live.name;candidate=here/'candidate'/live.name
assert not backup.exists() and not candidate.exists()
def manifest(p):return {str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file()}
def copy(src,dst):
 dst.mkdir(parents=True)
 for f in sorted(src.rglob('*')):
  assert not f.is_symlink();d=dst/f.relative_to(src)
  if f.is_dir():d.mkdir(exist_ok=True)
  else:shutil.copyfile(f,d);d.chmod(0o755 if 'MacOS' in f.parts else 0o644)
 assert manifest(src)==manifest(dst)
copy(live,backup);copy(live,candidate)
shim=Path('Contents/MacOS/libxedrv.dylib');assert hashlib.sha256((backup/shim).read_bytes()).hexdigest()=='dc34f1c5d94bb79409279902caeaf1f6ed6e0c481b2bf380fe34a79a3d40edc1';shutil.copyfile(here/'build/libxedrv.dylib',candidate/shim)
subprocess.run(['/usr/bin/codesign','--force','--sign','-',str(candidate)],check=True)
subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(candidate)],check=True)
a,b=manifest(backup),manifest(candidate);changed=[k for k in a if a[k]!=b.get(k)];allowed={str(shim),'Contents/_CodeSignature/CodeResources','Contents/MacOS/AppleIntelTGLGraphicsMTLDriver'};assert set(a)==set(b) and set(changed)<=allowed
# 主Metal驱动的全部执行代码必须保持原样，允许外层重新签名。
def text(data):
 magic,cpu,sub,ty,ncmd,sz,flags,res=struct.unpack_from('<8I',data);assert magic==0xfeedfacf;off=32
 for _ in range(ncmd):
  cmd,size=struct.unpack_from('<II',data,off)
  if cmd==0x19:
   n=struct.unpack_from('<I',data,off+64)[0]
   for i in range(n):
    sec=struct.unpack_from('<16s16sQQIIIIIIII',data,off+72+i*80)
    if sec[0].rstrip(b'\0')==b'__text':return data[sec[4]:sec[4]+sec[3]]
  off+=size
 raise ValueError('没有text段')
main=Path('Contents/MacOS/AppleIntelTGLGraphicsMTLDriver');assert text((backup/main).read_bytes())==text((candidate/main).read_bytes())
paths=[Path('/Volumes/OC/EFI'),Path('/Library/Extensions'),Path('/Library/GPUBundles/AppleIntelTGLGraphicsVADriver.bundle'),Path('/Library/GPUBundles/AppleIntelGraphicsShared.bundle')]
plan={'target':str(live),'backup':str(backup),'candidate':str(candidate),'before':a,'after':b,'protected':{str(p):manifest(p) for p in paths if p.exists()},'changed_files':changed,'main_metal_text_unchanged':True,'flag':'/Library/GPUBundles/asus-gva-native-v3.enabled','flag_contents':'ASUS-GVA v3: disable detached video layers; macOS 25G241\n','previous_shim_matches_v2':True,'native_policy_probe':json.loads((here/'native-probe.json').read_text()),'fullscreen_verified':False}
safe=here.parent/'gva-session-bypass/backup'/live.name
plan['safe_restore_source']=str(safe)
plan['safe_restore_manifest']=manifest(safe)
assert plan['safe_restore_manifest'][str(shim)]=='9e32a0e93507569edabfa76d688aa1cd8b5e281892aa22bc46b0e780a4e54a90'
prior=Path('/Library/GPUBundles/asus-gva-native-v2.enabled');plan['prior_flag_contents']=prior.read_text()
(here/'policy-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2));print(json.dumps({'changed_files':changed,'shim_sha256':b[str(shim)],'main_metal_text_unchanged':True},indent=2))
