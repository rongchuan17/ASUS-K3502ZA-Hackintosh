"""Export reviewed EFI candidate and exact current rollback; no USB writes."""
from pathlib import Path
import datetime,hashlib,json,plistlib,shutil,zipfile
from zoneinfo import ZoneInfo

p=Path(__file__).resolve().parent;root=p.parent
baseline=root/'native-rtc-log-v1/export/ASUS-NativeRTC-v1-candidate/EFI'
prior=json.loads((root/'native-rtc-log-v1/verification.json').read_text())
build=json.loads((p/'build-verification.json').read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(d):return {str(f.relative_to(d)):sha(f) for f in sorted(d.rglob('*')) if f.is_file()}
assert manifest(baseline)==prior['candidate_manifest']
assert sha(p/'project/build/NootedGreen.kext/Contents/MacOS/NootedGreen')==build['binary_sha256']
export=p/'export';export.mkdir(exist_ok=True)
candidate=export/'ASUS-FWIdle-NoDrop-v1-candidate';rollback=export/'ASUS-FWIdle-NoDrop-v1-rollback'
assert not candidate.exists() and not rollback.exists()
for folder in [candidate,rollback]:shutil.copytree(baseline,folder/'EFI',copy_function=shutil.copyfile)
config=candidate/'EFI/OC/config.plist';before=plistlib.loads(config.read_bytes());after=plistlib.loads(config.read_bytes())
key='7C436110-AB2A-4BBB-A880-FE41995C9F82';args=before['NVRAM']['Add'][key]['boot-args']
assert 'rtc=2' in args.split() and '-ngreenrc6fwnodrop' not in args.split() and '-ngreennorc6fw' not in args.split()
after['NVRAM']['Add'][key]['boot-args']=args.rstrip()+' -ngreenrc6fwnodrop'
config.write_bytes(plistlib.dumps(after,sort_keys=False))
test=plistlib.loads(config.read_bytes());test['NVRAM']['Add'][key]['boot-args']=args;assert test==before
assert 'boot-args' in after['NVRAM']['Delete'][key]
ng='OC/Kexts/NootedGreen.kext';shutil.rmtree(candidate/'EFI'/ng)
shutil.copytree(p/'project/build/NootedGreen.kext',candidate/'EFI'/ng,copy_function=shutil.copyfile)
expected=json.loads((root/'native-rtc-log-v1/expected-baseline.json').read_text())
expected['modules']['com.StezzaPilot.NootedGreen']=build['uuid'];expected['boot_args'].append('-ngreenrc6fwnodrop')
(p/'expected-baseline.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2)+'\n')
# Reuse the qualified RTC/identity collector, adding actual FW scalar checks.
collector=(root/'native-rtc-log-v1/collect.py').read_text().replace('from decode import decode','from native_rtc_decode import decode\nfrom qualify_fw import qualify')
needle="    expected=json.loads((here/'expected-baseline.json').read_text())"
assert collector.count(needle)==1
collector=collector.replace(needle,"    fw=run('fw-state.txt',['/usr/sbin/sysctl','debug.ngreen_asus_fw_drop','debug.ngreen_asus_fw_route']).decode()\n    acc=run('accelerator.plist',['/usr/sbin/ioreg','-a','-r','-c','IntelAccelerator','-l'])\n"+needle)
needle="    result['daily_function_confirmation_required']=True";assert collector.count(needle)==1
collector=collector.replace(needle,"    try: fw_check=qualify(fw,plistlib.loads(acc))\n    except Exception as exc: fw_check={'qualified':False,'error':str(exc)}\n    result['actual_fw_control']=fw_check\n    result['qualification_checks_pass']=bool(result['qualification_checks_pass'] and fw_check['qualified'])\n"+needle)
(p/'collect.py').write_text(collector)
shutil.copyfile(root/'native-rtc-log-v1/decode.py',p/'native_rtc_decode.py')
for folder in [candidate,rollback]:shutil.copyfile(p/'候选说明.md',folder/'先读.md')
for name in ['collect.py','native_rtc_decode.py','qualify_fw.py','expected-baseline.json']:
    shutil.copyfile(p/name,candidate/name)
shutil.copyfile(baseline/'OC/config.plist',p/'instrumented-control-config.plist')
a,b=manifest(rollback/'EFI'),manifest(candidate/'EFI');changed=[f for f in a if a[f]!=b.get(f)]
assert set(a)==set(b) and all(f=='OC/config.plist' or f.startswith(ng+'/') for f in changed)
assert 'OC/config.plist' in changed and ng+'/Contents/MacOS/NootedGreen' in changed
checks={'created_local':datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'candidate_uuid':build['uuid'],
        'candidate_binary_sha256':build['binary_sha256'],'rollback_uuid':'784060C7-220C-3635-81E9-9C359651EDD8',
        'candidate_manifest':b,'rollback_manifest':a,'changed_files':changed,'functional_config_change':'append -ngreenrc6fwnodrop only; rtc=2 retained',
        'binary_observation_change':'two read-only scalar OIDs and their one-time startup registration only',
        'preserved_BCS_UI_GGTT_source':True,'new_PM_hooks':False,'runtime_qualified':False,'physical_writes':[],'power_actions':[],'sleep_authorized':False,'archives':{}}
for folder in [candidate,rollback]:
    target=folder.with_suffix('.zip');assert not target.exists()
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(folder.rglob('*')):
            if f.is_file():z.write(f,str(f.relative_to(export)))
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        prefix=folder.name+'/EFI/';actual={n[len(prefix):]:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n.startswith(prefix)}
        assert actual==manifest(folder/'EFI')
    checks['archives'][target.name]={'sha256':sha(target),'bytes':target.stat().st_size}
(p/'export-verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in checks.items() if not k.endswith('_manifest')},ensure_ascii=False,indent=2))
