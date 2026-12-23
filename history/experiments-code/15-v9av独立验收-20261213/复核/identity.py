from pathlib import Path
import subprocess as sp,sys,plistlib,json,hashlib,re
root=Path(__file__).resolve().parents[2];c,=(root/'07-增量诊断').glob('20261213-v9av-*')
sys.path.insert(0,str(c/'deploy'))
import deploy_v9av as dv
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text(p):
 out=sp.check_output(['otool','-l',p],text=True)
 size,offset=re.search(r'sectname __text\s+segname __TEXT\s+addr \S+\s+size (\S+)\s+offset (\d+)',out).groups()
 return hashlib.sha256(p.read_bytes()[int(offset):int(offset)+int(size,0)]).hexdigest()
rec=read(c/'deploy/apply-live-20261213-224648.json')
prev=Path(rec['snapshot']); snap=read(prev/'backup-manifest.json')
old=dv.BASELINE_V24/'系统安装文件'
new=dv.preflight_candidates()
assert prev==Path(read(c/'deploy/backups/latest-prev.json')['snapshot'])
assert sha(prev/'EFI/OC/config.plist')==rec['before_config_sha256']
for item in dv.COMPONENTS:
 n=item['name'];p=Path(item['target_rel']);r=rec['userland_before_after'][n]
 a=sha('/'/p);b=sha(prev/p);h=sha(old/p)
 print(n,'live',a,'previous',b,'baseline',h)
 assert a==r['after_sha256']==new['components'][n]['sha256']
 assert b==r['before_sha256']==snap['files'][n]['sha256']
 assert h==item['v24_sha256']
 sp.run(['codesign','--verify','--strict','/'/p],check=True)
print('6/6 after, before, baseline, signatures OK')
bundle=Path(dv.MTL_BUNDLE_REL)
for base in [Path('/'),prev,old]:
 sp.run(['codesign','--verify','--deep','--strict',base/bundle],check=True)
p=bundle/'Contents/MacOS/AppleIntelTGLGraphicsMTLDriver'
print('Main text',text('/'/p))
assert text('/'/p)==text(prev/p)==text(old/p)
k=dv.KEXT_CANDIDATE_PATH/'Contents/MacOS/NootedGreen'
assert sha(k)==rec['binary_sha256']
assert rec['module_uuid'] in sp.check_output(['dwarfdump','--uuid',k],text=True)
print('kext',sha(k),rec['module_uuid'])
cfg=dv.update_oc_plist_for_kext((prev/'EFI/OC/config.plist').read_bytes(),dv.KEXT_CANDIDATE_NAME,'NootedGreen v9av-FullFix (v24 ShutdownFixV2 + P1-A cross-engine freeze/CSB split)')
assert hashlib.sha256(cfg).hexdigest()==rec['after_config_sha256']
print('reconstructed config OK',rec['after_config_sha256'])
for directory in [dv.BASELINE_V24,old]:
 try:print(directory.name,'resolved',len(dv.find_v24_userland_sources(directory)))
 except RuntimeError as err:print(directory.name,err)
