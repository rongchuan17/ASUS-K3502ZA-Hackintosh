"""Local package only. This script never accesses the physical EFI volume."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,plistlib,shutil,subprocess,uuid

ROOT=Path(__file__).resolve().parent
AUDIT=ROOT.parent
BASE=AUDIT/'actual-gpu-power-route-20261102/current-baseline-content-20261102-150349'
EFI=BASE/'backup/EFI'
CONFIG='OC/config.plist';NG='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def filemap(p):return {str(x.relative_to(p)):digest(x) for x in sorted(p.rglob('*')) if x.is_file()}
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def run(argv):
    p=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    assert p.returncode==0,(argv,p.stdout,p.stderr)
    return p.stdout

build=json.loads((ROOT/'candidate-build/result.json').read_text())
assert build['source_manifest_unchanged']
current=filemap(ROOT/'project/src/NootedGreen')
assert current==json.loads((ROOT/'candidate-build/source-manifest-after.json').read_text())
assert all(json.loads((ROOT/(mode+'-result.json')).read_text())['all_passed'] for mode in ['asan','tsan'])
base=json.loads((BASE/'backup-manifest.json').read_text());assert len(base)==305 and filemap(EFI)==base
snapshot=json.loads((AUDIT/'worker-pm-repair-20261103/readonly-20261103-180902/snapshot.json').read_text());assert snapshot['all_passed']
assert snapshot['boot_uuid']=='B9E80D0D-ED58-4654-8816-72035D6EB12B'
case=ROOT/'case.json'
if not case.exists():save(case,{'case_uuid':str(uuid.uuid4()),'created_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()})
cid=json.loads(case.read_text())['case_uuid']
package=ROOT/'review-package';package.mkdir(exist_ok=False)
for profile in ['candidate','rollback']:
    for relative in [CONFIG,NG]:
        to=package/profile/relative;to.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(EFI/relative,to)
candidate_binary=ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert digest(candidate_binary)==build['sha256']
shutil.copyfile(candidate_binary,package/'candidate'/NG)
cfg=plistlib.loads((EFI/CONFIG).read_bytes());old=plistlib.loads((EFI/CONFIG).read_bytes())
args=cfg['NVRAM']['Add'][GUID]['boot-args'];assert '-ngreenasusdirectlrca' not in args.split()
cfg['NVRAM']['Add'][GUID]['boot-args']=args.rstrip()+' -ngreenasusdirectlrca'
(package/'candidate'/CONFIG).write_bytes(plistlib.dumps(cfg,fmt=plistlib.FMT_XML,sort_keys=False))
back=plistlib.loads((package/'candidate'/CONFIG).read_bytes());back['NVRAM']['Add'][GUID]['boot-args']=args;assert back==old
# Exact physical-bundle simulation: Info/CodeResources remain from B366.
mixed=ROOT/'mixed-bundle-check/NootedGreen.kext';mixed.parent.mkdir()
shutil.copytree(EFI/'OC/Kexts/NootedGreen.kext',mixed)
shutil.copyfile(candidate_binary,mixed/'Contents/MacOS/NootedGreen')
run(['/usr/bin/codesign','--verify','--strict',str(mixed)])
for relative in ['Contents/Info.plist','Contents/_CodeSignature/CodeResources']:
    assert digest(mixed/relative)==digest(ROOT/'candidate-build/NootedGreen.kext'/relative)
m={'case_uuid':cid,'kind':'GGTT direct LRCA ordinary-startup qualification',
   'created_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
   'partition_uuid':'44850DE5-5A93-43B2-AAC9-C455AF6047E4',
   'preinstall_boot_uuid':snapshot['boot_uuid'],
   'kernel_uuid':'1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
   'baseline_ng_uuid':'B3665127-95AA-3C4A-8E14-FA46D01A8263',
   'candidate_ng_uuid':build['module_uuid'],'candidate_ng_sha256':build['sha256'],
   'native_images':{'as.vit9696.Lilu':'38ACFA46-F60C-3795-B868-EF32F98C78ED',
       'com.xxxxx.driver.AppleIntelTGLGraphics':'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D',
       'com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer':'B96A8448-9D17-3F78-B76D-15A0B359A9A0'},
   'original_markers':snapshot['repair_markers'],'timing_guard':list(snapshot['timing_guard']),
   'baseline_manifest':str(BASE/'backup-manifest.json'),'baseline_backup':str(EFI),
   'baseline_EFI_regular_files':305,'changed_existing_files':[CONFIG,NG],
   'candidate_files':filemap(package/'candidate'),'rollback_files':filemap(package/'rollback'),
   'controller_sha256':digest(ROOT/'control.py'),'build_source_manifest_sha256':build['source_manifest_sha256'],
   'rescue_directory':'ASUS-DL1-'+cid.replace('-','')[:12],
   'authorization_basis':'Current user request: 向下推进吧，修复睡眠问题；继续；已手动重启，继续推进。 Reversible installation within repair scope.',
   'assistant_power_actions_authorized':False,'sleep_test_ready':False,
   'sleep_fixed':False,'PM_binding_enabled':False,'ordinary_startup_qualified':False,
   'installable_scope':'ordinary startup qualification only',
   'semantic_config_changes':['NVRAM/Add/'+GUID+'/boot-args: append -ngreenasusdirectlrca'],
   'fan_and_other_original_config_values_preserved':True,'mixed_bundle_strict_signature_passed':True,
   'power_actions':[],'physical_EFI_writes':[]}
save(ROOT/'candidate-manifest.json',m)
print(json.dumps({'case_uuid':cid,'candidate_uuid':build['module_uuid'],'candidate_sha256':build['sha256'],'package':str(package),'mixed_signature_passed':True}))
