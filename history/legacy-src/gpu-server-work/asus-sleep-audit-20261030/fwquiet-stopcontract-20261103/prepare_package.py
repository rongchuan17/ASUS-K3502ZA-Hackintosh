"""Exact local package from the recovered B366 state. No physical writes."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,plistlib,shutil,subprocess,uuid

ROOT=Path(__file__).resolve().parent
AUDIT=ROOT.parent
BASE=AUDIT/'actual-gpu-power-route-20261102/current-baseline-content-20261102-150349'
EFI=BASE/'backup/EFI'
CONFIG='OC/config.plist'
NG='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(f.relative_to(p)):digest(f) for f in sorted(p.rglob('*')) if f.is_file()}
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')

build=json.loads((ROOT/'candidate-build/result.json').read_text())
check=json.loads((ROOT/'verification.json').read_text())
assert check['pass'] and check['FW_awake_cutoff_body_and_ownership_preserved']
assert build['source_manifest_unchanged'] and files(ROOT/'project/src/NootedGreen')==json.loads((ROOT/'candidate-build/source-manifest-after.json').read_text())
assert digest(ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen')==build['sha256']
base=json.loads((BASE/'backup-manifest.json').read_text())
assert len(base)==305 and files(EFI)==base
recovery=AUDIT/'worker-pm-repair-20261103/readonly-20261103-204925/snapshot.json'
runtime=json.loads(recovery.read_text())
assert runtime['all_passed'] and runtime['boot_uuid']=='AC0E7354-A37C-4207-833A-0B95608CCF1E'
prior=json.loads((AUDIT/'fw-idle-awake-quiesce-20261103/candidate-manifest.json').read_text())
cid=str(uuid.uuid4())
save(ROOT/'case.json',{'case_uuid':cid,'created_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'phase':'prepared_not_installed','sleep_fixed':False})
package=ROOT/'review-package'
package.mkdir(exist_ok=False)
for profile in ['candidate','rollback']:
    for relative in [CONFIG,NG]:
        to=package/profile/relative
        to.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(EFI/relative,to)
binary=ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
shutil.copyfile(binary,package/'candidate'/NG)
cfg=plistlib.loads((EFI/CONFIG).read_bytes())
old=plistlib.loads((EFI/CONFIG).read_bytes())
args=cfg['NVRAM']['Add'][GUID]['boot-args']
flags=['-ngreenasusdirectlrca','-ngreenasusfwquietqual','-ngreenasusstopcontract']
assert not any(flag in args.split() for flag in flags)
cfg['NVRAM']['Add'][GUID]['boot-args']=args.rstrip()+' '+' '.join(flags)
(package/'candidate'/CONFIG).write_bytes(plistlib.dumps(cfg,fmt=plistlib.FMT_XML,sort_keys=False))
roundtrip=plistlib.loads((package/'candidate'/CONFIG).read_bytes())
roundtrip['NVRAM']['Add'][GUID]['boot-args']=args
assert roundtrip==old and runtime['bootargs']==args.strip()
mixed=ROOT/'mixed-bundle-check/NootedGreen.kext'
mixed.parent.mkdir()
shutil.copytree(EFI/'OC/Kexts/NootedGreen.kext',mixed)
shutil.copyfile(binary,mixed/'Contents/MacOS/NootedGreen')
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(mixed)],capture_output=True,check=True)
for relative in ['Contents/Info.plist','Contents/_CodeSignature/CodeResources']:
    assert digest(mixed/relative)==digest(ROOT/'candidate-build/NootedGreen.kext'/relative)
m={**prior,'case_uuid':cid,'kind':'Exact native shutdown stop contract with unchanged C854 awake watchdog cutoff',
   'created_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
   'preinstall_boot_uuid':runtime['boot_uuid'],'preinstall_ng_uuid':prior['baseline_ng_uuid'],'preinstall_bootargs':runtime['bootargs'],
   'candidate_ng_uuid':build['module_uuid'],'candidate_ng_sha256':build['sha256'],
   'baseline_manifest':str(BASE/'backup-manifest.json'),'baseline_backup':str(EFI),
   'candidate_files':files(package/'candidate'),'rollback_files':files(package/'rollback'),
   'controller_sha256':digest(ROOT/'control.py'),'build_source_manifest_sha256':build['source_manifest_sha256'],
   'rescue_directory':'ASUS-SC1-'+cid.replace('-','')[:12],
   'authorization_basis':'Current user request to repair sleep and continue engineering. Reversible exact two-file ordinary-startup candidate installation. No automatic power action or historical sleep permission reused.',
   'sleep_test_ready':False,'sleep_fixed':False,'ordinary_startup_qualified':False,
   'semantic_config_changes':['Append direct LRCA, awake FW cutoff, and exact native stop-contract opt-in flags; other plist values unchanged'],
   'relative_to_C854_change':'Existing stop wrapper forwards native stop once and skips all reset-specific pre/post only for exact validated power0/serviceStop caller PCs. C854 ownership, FW body, cutoff and all other source files unchanged.',
   'relative_to_current_runtime_change':'B366 plus previously startup-tested direct LRCA and awake FW cutoff, plus newly reviewed stop-contract guard.',
   'qualification_requires':prior['qualification_requires']+['stop status v1/96 bytes requested=validated=enabled=1 error=reserved=0','stop root markers match; shutdown branch counts reported separately even if zero'],
   'active_sleep_route_coverage_proven':False,'no_new_native_entry_hook':True,
   'baseline_recovery_snapshot':str(recovery),'power_actions':[],'physical_EFI_writes':[]}
save(ROOT/'candidate-manifest.json',m)
print(json.dumps({'case_uuid':cid,'candidate_uuid':build['module_uuid'],'candidate_sha256':build['sha256'],'mixed_signature_passed':True,'physical_writes':[],'power_actions':[]}))
