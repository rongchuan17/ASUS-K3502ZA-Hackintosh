"""Install only the reviewed executable and boot-arg; never perform power actions."""
from pathlib import Path
import datetime,hashlib,json,os,plistlib,subprocess
R=Path(__file__).resolve().parent
E=Path('/Volumes/OC/EFI/OC')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
manifest=lambda:{str(p.relative_to(E)):sha(p) for p in E.rglob('*') if p.is_file()}
proof=json.loads((R/'verification.json').read_text())
expected=json.loads((R/'efi-before-manifest.json').read_text())
binary=R/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
config=R/'config.candidate.plist'
targets={'Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen':binary,'config.plist':config}
assert sha(binary)==proof['candidate_sha256']
assert sha(R/'efi-before/NootedGreen')==proof['backup_binary_sha256']
assert sha(R/'efi-before/config.plist')==proof['backup_config_sha256']
old=plistlib.loads((R/'efi-before/config.plist').read_bytes())
new=plistlib.loads(config.read_bytes())
guid='7C436110-AB2A-4BBB-A880-FE41995C9F82'
assert new['NVRAM']['Add'][guid]['boot-args'].split()==old['NVRAM']['Add'][guid]['boot-args'].split()+['-ngreenecdeepsleep']
check=plistlib.loads(config.read_bytes());check['NVRAM']['Add'][guid]['boot-args']=old['NVRAM']['Add'][guid]['boot-args'];assert check==old
assert any(x.get('Enabled') and x.get('BundlePath')=='NootedGreen.kext' for x in new['Kernel']['Add'])
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(binary.parents[2])],check=True)
before=manifest();assert before==expected,'EFI changed since preparation; merge/review required'
written=[]
try:
 for rel,src in targets.items():
  dest=E/rel;temp=dest.with_name(dest.name+'.ecdeep-install.tmp')
  assert not temp.exists()
  with temp.open('xb') as f:
   f.write(src.read_bytes());f.flush();os.fsync(f.fileno())
  assert sha(temp)==sha(src)
  os.replace(temp,dest);written.append(rel)
 after=manifest()
 changed=sorted(k for k in before if before[k]!=after.get(k))
 assert changed==sorted(targets)
 assert set(before)==set(after)
 for rel,src in targets.items():assert after[rel]==sha(src)
except Exception:
 for rel in reversed(written):
  src=R/'efi-before'/('config.plist' if rel=='config.plist' else 'NootedGreen')
  dest=E/rel
  with dest.open('wb') as f:f.write(src.read_bytes());f.flush();os.fsync(f.fileno())
 for rel in targets:
  temp=(E/rel).with_name((E/rel).name+'.ecdeep-install.tmp')
  if temp.exists():temp.unlink()
 raise
receipt={'installed_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'installed':True,'module_uuid':'5B2D8B8B-CAE1-3D59-8125-698EE57F6312','changed':changed,'before':{k:before[k] for k in changed},'after':{k:after[k] for k in changed},'other_EFI_OC_files_unchanged':True,'boot_arg_added':'-ngreenecdeepsleep','backups':str(R/'efi-before'),'ordinary_boot_qualified':False,'power_actions':[]}
(R/'efi-after-manifest.json').write_text(json.dumps(after,indent=2)+'\n')
(R/'installation-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,ensure_ascii=False,indent=2))
