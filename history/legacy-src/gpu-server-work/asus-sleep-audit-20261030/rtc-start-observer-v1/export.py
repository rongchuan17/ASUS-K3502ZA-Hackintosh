"""Export reviewed EFI + independent observer. Never writes physical EFI."""
from pathlib import Path
import json,shutil,plistlib,hashlib,subprocess,datetime
from zoneinfo import ZoneInfo
p=Path(__file__).resolve().parent;root=p.parent
case=root/'preboot-capture-v1/cases/sleep-rtc-ui-20261031-131509'
reviewed=json.loads((case/'adopted-code-manifest.json').read_text())
current=json.loads((p/'current-baseline-check.json').read_text());assert not current['changed']
source=Path(current['efi']);assert current['partition_uuid']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
# Recheck source at export time; refuse drift.
assert all((source/f).is_file() and sha(source/f)==h for f,h in reviewed.items())
export=p/'export';export.mkdir(exist_ok=True)
base=export/'ASUS-RTCStart-v1-rollback';candidate=export/'ASUS-RTCStart-v1-candidate'
assert not base.exists() and not candidate.exists()
for folder in [base,candidate]:
 for f,h in reviewed.items():
  dest=folder/'EFI'/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/f,dest);assert sha(dest)==h
cfg=candidate/'EFI/OC/config.plist';before=plistlib.loads(cfg.read_bytes());after=plistlib.loads(cfg.read_bytes())
key='7C436110-AB2A-4BBB-A880-FE41995C9F82'
args=after['NVRAM']['Add'][key]['boot-args'];assert '-asusrtctrace' not in args.split()
after['NVRAM']['Add'][key]['boot-args']=args.rstrip()+' -asusrtctrace'
entry={'Arch':'x86_64','BundlePath':'ASUSRTCObserve.kext','Comment':'RTC startup observation v1; no extra hardware IO','Enabled':True,'ExecutablePath':'Contents/MacOS/ASUSRTCObserve','MaxKernel':'25.99.99','MinKernel':'25.0.0','PlistPath':'Contents/Info.plist'}
addons=after['Kernel']['Add'];idx=[i for i,e in enumerate(addons) if e['BundlePath']=='Lilu.kext'];assert len(idx)==1 and addons[idx[0]]['Enabled'];addons.insert(idx[0]+1,entry)
cfg.write_bytes(plistlib.dumps(after,sort_keys=False))
shutil.copytree(p/'build/ASUSRTCObserve.kext',candidate/'EFI/OC/Kexts/ASUSRTCObserve.kext',copy_function=shutil.copyfile)
# Structural diff has exactly the two intended configuration edits.
check=plistlib.loads(cfg.read_bytes());check['Kernel']['Add'].pop(idx[0]+1);check['NVRAM']['Add'][key]['boot-args']=args;assert check==before
for f,h in reviewed.items():
 if f!='OC/config.plist':assert sha(candidate/'EFI'/f)==h
manifest=lambda folder:{str(f.relative_to(folder)):sha(f) for f in folder.rglob('*') if f.is_file()}
m0=manifest(base/'EFI');m1=manifest(candidate/'EFI')
changes=[f for f in m0 if m0[f]!=m1.get(f)];added=[f for f in m1 if f not in m0];assert changes==['OC/config.plist'];assert all(f.startswith('OC/Kexts/ASUSRTCObserve.kext/') for f in added)
notes={'created_local':datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'baseline_partition_uuid':current['partition_uuid'],'baseline_ng_uuid':'784060C7-220C-3635-81E9-9C359651EDD8','baseline_files_verified':len(reviewed),'changed_existing_files':changes,'new_files':added,'config_structural_changes':['Kernel.Add one observer after Lilu','append -asusrtctrace only'],'baseline_manifest':m0,'candidate_manifest':m1,'physical_efi_writes':[],'power_actions':[],'runtime_qualified':False,'sleep_authorized':False,'scope':'Export only. First proposed hardware step is ordinary boot qualification, no sleep.'}
(p/'export-verification.json').write_text(json.dumps(notes,ensure_ascii=False,indent=2)+'\n')
for d in [base,candidate]:
 for name in ['decode.py','collect.py','native-guards.json']:
  shutil.copyfile(p/name,d/name)
print(json.dumps({'candidate':str(candidate),'rollback':str(base),'changed':changes,'added':added},ensure_ascii=False,indent=2))
