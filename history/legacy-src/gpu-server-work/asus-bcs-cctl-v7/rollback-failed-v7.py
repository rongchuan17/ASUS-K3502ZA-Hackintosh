from pathlib import Path
import hashlib,json,shutil,os,datetime,subprocess
r=Path(__file__).resolve().parent
d=Path((r/'latest-deployment.txt').read_text().strip())
prior=json.loads((d/'result.json').read_text()); plan=json.loads((d/'plan.json').read_text())
efi=Path(plan['efi_root'])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def replace(src,dst):
 tmp=dst.with_name('.'+dst.name+'.bcs-rollback-staging')
 assert not tmp.exists()
 try:
  shutil.copyfile(src,tmp);assert sha(tmp)==sha(src)
  with tmp.open('rb') as f:os.fsync(f.fileno())
  os.replace(tmp,dst)
 finally:
  if tmp.exists():tmp.unlink()
assert manifest(efi)==prior['after_manifest'],'EFI changed since deployment'
assert manifest(d/'backup/EFI')==plan['backup_manifest']
out=r/('rollback-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir()
shutil.copytree(efi,out/'backup/EFI');assert manifest(out/'backup/EFI')==prior['after_manifest']
rels=['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen','OC/config.plist']
changed=[]
try:
 for rel in rels:
  changed.append(rel);replace(d/'backup/EFI'/rel,efi/rel)
 assert manifest(efi)==plan['backup_manifest']
 subprocess.run(['/usr/bin/codesign','--verify','--strict',str(efi/'OC/Kexts/NootedGreen.kext')],check=True)
 subprocess.run(['/usr/bin/plutil','-lint',str(efi/'OC/config.plist')],check=True)
except Exception:
 for rel in reversed(changed):replace(out/'backup/EFI'/rel,efi/rel)
 assert manifest(efi)==prior['after_manifest']
 raise
result=dict(status='restored_v5_on_disk',runtime_still='v7 until next manual reboot',changed_files=rels,backup=str(out/'backup/EFI'),full_manifest_verified=True,power_operation_performed=False,after_manifest=manifest(efi))
(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
(r/'latest-rollback.txt').write_text(str(out)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='after_manifest'},ensure_ascii=False,indent=2))
