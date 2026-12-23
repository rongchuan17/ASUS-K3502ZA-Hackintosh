"""Remove only the experiment boot-arg from EFI config; no power action."""
from pathlib import Path
import hashlib,json,plistlib,os,datetime
R=Path(__file__).resolve().parent;E=Path('/Volumes/OC/EFI/OC');dest=E/'config.plist'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
manifest=lambda:{str(p.relative_to(E)):sha(p) for p in E.rglob('*') if p.is_file()}
expected=json.loads((R/'efi-after-manifest.json').read_text());before=manifest();assert before==expected,'EFI drift; review before update'
b=dest.read_bytes();cfg=plistlib.loads(b);guid='7C436110-AB2A-4BBB-A880-FE41995C9F82';args=cfg['NVRAM']['Add'][guid]['boot-args'];words=args.split();assert words.count('-ngreenecdeepsleep')==1
cfg['NVRAM']['Add'][guid]['boot-args']=' '.join(x for x in words if x!='-ngreenecdeepsleep');new=plistlib.dumps(cfg,sort_keys=False)
check=plistlib.loads(new);check['NVRAM']['Add'][guid]['boot-args']=args;assert check==plistlib.loads(b)
backup=R/'config.before-disable.plist';assert not backup.exists();backup.write_bytes(b)
(R/'config.disabled.plist').write_bytes(new);temp=dest.with_name('config.ecdeep-disable.tmp');assert not temp.exists()
try:
 with temp.open('xb') as f:f.write(new);f.flush();os.fsync(f.fileno())
 assert temp.read_bytes()==new;os.replace(temp,dest)
 assert dest.read_bytes()==new
 after=manifest();assert set(before)==set(after);assert [k for k in before if before[k]!=after[k]]==['config.plist']
except Exception:
 if temp.exists():temp.unlink()
 if dest.read_bytes()!=b:
  with dest.open('wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 raise
receipt={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'changed':['config.plist'],'removed_boot_arg':'-ngreenecdeepsleep','before_sha256':before['config.plist'],'after_sha256':after['config.plist'],'other_EFI_OC_files_unchanged':True,'experiment_disabled_on_disk':True,'experiment_still_applied_this_boot':True,'requires_next_boot_to_disable':True,'kext_binary_retained':True,'power_actions':[]}
(R/'disable-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');(R/'efi-disabled-manifest.json').write_text(json.dumps(after,indent=2)+'\n');print(json.dumps(receipt,ensure_ascii=False,indent=2))
