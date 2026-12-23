"""Prepare isolated native RTC log candidate and clean rollback. No EFI writes."""
from pathlib import Path
import hashlib,json,plistlib,shutil,zipfile

p=Path(__file__).resolve().parent;root=p.parent
previous=root/'rtc-start-observer-v1'
install=previous/'install-20261031-190046'
source=install/'backup/EFI'
approved=json.loads((root/'preboot-capture-v1/cases/sleep-rtc-ui-20261031-131509/adopted-code-manifest.json').read_text())
key='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
assert all((source/f).is_file() and sha(source/f)==v for f,v in approved.items())
export=p/'export';export.mkdir(exist_ok=True)
candidate=export/'ASUS-NativeRTC-v1-candidate';rollback=export/'ASUS-NativeRTC-v1-rollback'
assert not candidate.exists() and not rollback.exists()
for folder in [candidate,rollback]:
    for name,value in approved.items():
        dest=folder/'EFI'/name;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/name,dest);assert sha(dest)==value
config=candidate/'EFI/OC/config.plist'
before=plistlib.loads(config.read_bytes());after=plistlib.loads(config.read_bytes())
args=before['NVRAM']['Add'][key]['boot-args']
assert not any(x.startswith('rtc=') or x=='-asusrtctrace' for x in args.split())
assert not any(x['BundlePath']=='ASUSRTCObserve.kext' for x in after['Kernel']['Add'])
after['NVRAM']['Add'][key]['boot-args']=args.rstrip()+' rtc=2'
config.write_bytes(plistlib.dumps(after,sort_keys=False))
check=plistlib.loads(config.read_bytes());check['NVRAM']['Add'][key]['boot-args']=args
assert check==before
assert 'boot-args' in after['NVRAM']['Delete'][key]
expected=json.loads((previous/'expected-baseline.json').read_text())
expected['modules'].pop('org.asus.sleep.RTCObserve')
expected['boot_args']=[x for x in expected['boot_args'] if x!='-asusrtctrace']+['rtc=2']
(p/'expected-baseline.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2)+'\n')
def manifest(d): return {str(f.relative_to(d)):sha(f) for f in sorted(d.rglob('*')) if f.is_file()}
base=manifest(rollback/'EFI');new=manifest(candidate/'EFI')
assert set(base)==set(new)==set(approved)
changed=[f for f in base if base[f]!=new[f]];assert changed==['OC/config.plist']
verification={'physical_efi_writes':[],'power_actions':[],'runtime_qualified':False,'sleep_authorized':False,
              'source_pre_observer_backup':str(source),'baseline_files':len(base),
              'changed_from_clean_UI_BCS_baseline':changed,'config_change':'append rtc=2 only',
              'difference_from_current_v1':'restore clean baseline config, then append rtc=2; no ASUSRTCObserve Kernel.Add or -asusrtctrace',
              'baseline_manifest':base,'candidate_manifest':new,
              'ng_uuid':expected['modules']['com.StezzaPilot.NootedGreen'],
              'native_rtc_uuid':expected['modules']['com.apple.driver.AppleRTC'],
              'startup_first_step':'User-authorized ordinary boot qualification only; no sleep.'}
for folder in [candidate,rollback]:
    shutil.copyfile(p/'说明与停止条件.md',folder/'先读.md')
for name in ['collect.py','decode.py','expected-baseline.json']:
    shutil.copyfile(p/name,candidate/name)
verification['archives']={}
for folder in [candidate,rollback]:
    target=folder.with_suffix('.zip');assert not target.exists()
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(folder.rglob('*')):
            if f.is_file(): z.write(f,str(f.relative_to(export)))
    with zipfile.ZipFile(target) as z: assert z.testzip() is None
    verification['archives'][target.name]={'sha256':sha(target),'bytes':target.stat().st_size}
(p/'verification.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in verification.items() if not k.endswith('_manifest')},ensure_ascii=False,indent=2))
