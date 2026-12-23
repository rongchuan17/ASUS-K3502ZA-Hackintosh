"""Local ordinary-startup package. No physical EFI or power operations."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,plistlib,shutil,subprocess,uuid
ROOT=Path(__file__).resolve().parent;AUDIT=ROOT.parent
BASE=AUDIT/'actual-gpu-power-route-20261102/current-baseline-content-20261102-150349';EFI=BASE/'backup/EFI'
CONFIG='OC/config.plist';NG='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen';GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(f.relative_to(p)):digest(f) for f in sorted(p.rglob('*')) if f.is_file()}
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
build=json.loads((ROOT/'candidate-build/result.json').read_text());assert build['source_manifest_unchanged']
assert files(ROOT/'project/src/NootedGreen')==json.loads((ROOT/'candidate-build/source-manifest-after.json').read_text())
for mode in ['asan','tsan']:
    test=json.loads((ROOT/(mode+'-result.json')).read_text());assert test['all_passed']
    assert all(digest(ROOT/name)==value for name,value in test['source_sha256'].items())
base=json.loads((BASE/'backup-manifest.json').read_text());assert len(base)==305 and files(EFI)==base
prior=AUDIT/'ggtt-direct-repair-20261103'
q=Path((prior/'latest-qualification.txt').read_text().strip())
conclusion=json.loads((q/'reviewed-conclusion.json').read_text());assert conclusion['ordinary_startup_operational_passed'] and conclusion['user_daily_functions_confirmed']
runtime=json.loads((q/'runtime.json').read_text());assert runtime['boot_uuid']==conclusion['boot_uuid']=='206D478F-152E-43C5-947C-EEC1195C29FD'
oldManifest=json.loads((prior/'candidate-manifest.json').read_text())
case=ROOT/'case.json'
if not case.exists():save(case,{'case_uuid':str(uuid.uuid4()),'created_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()})
cid=json.loads(case.read_text())['case_uuid'];package=ROOT/'review-package';package.mkdir(exist_ok=False)
for profile in ['candidate','rollback']:
    for relative in [CONFIG,NG]:
        to=package/profile/relative;to.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(EFI/relative,to)
binary=ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen';assert digest(binary)==build['sha256'];shutil.copyfile(binary,package/'candidate'/NG)
cfg=plistlib.loads((EFI/CONFIG).read_bytes());old=plistlib.loads((EFI/CONFIG).read_bytes());args=cfg['NVRAM']['Add'][GUID]['boot-args']
assert '-ngreenasusdirectlrca' not in args.split() and '-ngreenasusfwquietqual' not in args.split()
cfg['NVRAM']['Add'][GUID]['boot-args']=args.rstrip()+' -ngreenasusdirectlrca -ngreenasusfwquietqual'
(package/'candidate'/CONFIG).write_bytes(plistlib.dumps(cfg,fmt=plistlib.FMT_XML,sort_keys=False))
back=plistlib.loads((package/'candidate'/CONFIG).read_bytes());back['NVRAM']['Add'][GUID]['boot-args']=args;assert back==old
mixed=ROOT/'mixed-bundle-check/NootedGreen.kext';mixed.parent.mkdir();shutil.copytree(EFI/'OC/Kexts/NootedGreen.kext',mixed);shutil.copyfile(binary,mixed/'Contents/MacOS/NootedGreen')
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(mixed)],capture_output=True,check=True)
for relative in ['Contents/Info.plist','Contents/_CodeSignature/CodeResources']:assert digest(mixed/relative)==digest(ROOT/'candidate-build/NootedGreen.kext'/relative)
m={'case_uuid':cid,'kind':'FW idle watchdog awake quiescence ordinary-startup qualification',
   'created_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'partition_uuid':'44850DE5-5A93-43B2-AAC9-C455AF6047E4',
   'preinstall_boot_uuid':runtime['boot_uuid'],'preinstall_ng_uuid':oldManifest['candidate_ng_uuid'],'preinstall_bootargs':runtime['bootargs'],
   'baseline_ng_uuid':oldManifest['baseline_ng_uuid'],'kernel_uuid':oldManifest['kernel_uuid'],'native_images':oldManifest['native_images'],
   'candidate_ng_uuid':build['module_uuid'],'candidate_ng_sha256':build['sha256'],'original_markers':oldManifest['original_markers'],'timing_guard':oldManifest['timing_guard'],
   'baseline_manifest':str(BASE/'backup-manifest.json'),'baseline_backup':str(EFI),'baseline_EFI_regular_files':305,
   'changed_existing_files':[CONFIG,NG],'candidate_files':files(package/'candidate'),'rollback_files':files(package/'rollback'),
   'controller_sha256':digest(ROOT/'control.py'),'build_source_manifest_sha256':build['source_manifest_sha256'],
   'rescue_directory':'ASUS-FQ1-'+cid.replace('-','')[:12],
   'authorization_basis':'Current user repair instruction and repeated 继续, including continuation after successful direct candidate startup. Reversible ordinary-startup installation; no inherited historical sleep permission.',
   'assistant_power_actions_authorized':False,'sleep_test_ready':False,'sleep_fixed':False,'ordinary_startup_qualified':False,
   'automatic_software_action':'At 60s from FW watchdog start, independent ONCE call drains and pauses ONLY the original optional idle watchdog until next boot. No sleep/restart/display/fan action.',
   'original_FW_body_and_core_forceWake_preserved':True,'new_native_entry_hooks':False,'PM_callbacks_changed':False,
   'semantic_config_changes':['Append already startup-tested -ngreenasusdirectlrca and new -ngreenasusfwquietqual; all other plist values identical'],
   'relative_to_current_runtime_change':'Only FW watchdog ONCE ownership and awake 60s cutoff; previous direct LRCA source preserved',
   'fan_and_other_original_config_values_preserved':True,'mixed_bundle_strict_signature_passed':True,
   'qualification_requires':['same candidate boot','Sleep Count 0','phase3/errors0/TimerPaused/no inBody','dispatches>0 and dispatches==completed','dispatch/completion/rearm counters frozen across two samples','original fixes/native images/direct runtime markers','user daily functions'],
   'conditional_direct_source_repair_hardware_qualified':False,'power_actions':[],'physical_EFI_writes':[]}
save(ROOT/'candidate-manifest.json',m)
print(json.dumps({'case_uuid':cid,'candidate_uuid':build['module_uuid'],'candidate_sha256':build['sha256'],'package':str(package),'mixed_signature_passed':True}))
