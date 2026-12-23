"""Install reviewed v2 executable only; no config edits or power actions."""
from pathlib import Path
import datetime, hashlib,json,os,subprocess
R=Path(__file__).resolve().parent;E=Path('/Volumes/OC/EFI/OC')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
manifest=lambda:{str(p.relative_to(E)):sha(p) for p in E.rglob('*') if p.is_file()}
expected=json.loads((R/'efi-before-manifest.json').read_text())
result=json.loads((R/'candidate-build/result.json').read_text())
rel='Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
src=R/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen';dest=E/rel
backup=R/'efi-before/NootedGreen';temp=dest.with_name(dest.name+'.ecdeep-v2.tmp')
assert sha(src)==result['sha256']=='3180915c4b20ee5d0b234bcf88d36562ca441039d620d9e1c57c2f1a49352983'
assert sha(backup)==expected[rel]
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(src.parents[2])],check=True)
before=manifest();assert before==expected,'EFI drift: review changes before installing'
assert not temp.exists()
replaced=False
try:
 with temp.open('xb') as f:
  f.write(src.read_bytes());f.flush();os.fsync(f.fileno())
 assert sha(temp)==sha(src)
 os.replace(temp,dest);replaced=True
 subprocess.run(['/usr/bin/codesign','--verify','--strict',str(dest.parents[2])],check=True)
 after=manifest()
 assert set(before)==set(after)
 assert sorted(k for k in before if before[k]!=after[k])==[rel]
 assert after[rel]==sha(src)
except Exception:
 if replaced:
  with dest.open('wb') as f:
   f.write(backup.read_bytes());f.flush();os.fsync(f.fileno())
 if temp.exists():temp.unlink()
 raise
receipt={'installed_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'installed':True,'module_uuid':result['module_uuid'],'changed':[rel],'before_sha256':before[rel],'after_sha256':after[rel],'config_unchanged':True,'other_EFI_OC_files_unchanged':True,'signature_verified':True,'backups':str(R/'efi-before'),'ordinary_boot_qualified':False,'power_actions':[]}
(R/'efi-after-manifest.json').write_text(json.dumps(after,indent=2)+'\n')
(R/'installation-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(receipt,ensure_ascii=False,indent=2))
