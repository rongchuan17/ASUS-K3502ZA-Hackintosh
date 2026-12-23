"""Workspace-only backup/package preparation. No physical writes or power actions."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import copy,difflib,hashlib,json,plistlib,re,shutil,subprocess,zipfile
from host_common import files,digest,verify_volume
ROOT=Path(__file__).resolve().parent;V=Path('/Volumes/OC');GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
case=json.loads((ROOT/'case.json').read_text());build=json.loads((ROOT/'build-result.json').read_text());verification=json.loads((ROOT/'checks/verification.json').read_text());assert verification['host_actual_core_sanitizers_passed'];partition='44850DE5-5A93-43B2-AAC9-C455AF6047E4';verify_volume(partition)
expected=json.loads((ROOT.parent/'stage-journal-v3/checks/baseline.json').read_text())['efi_manifest'];expected.update(json.loads((ROOT.parent/'stage-journal-v3/candidate-manifest.json').read_text())['new_kext_files']);expected.update(json.loads((ROOT.parent/'rtc-alarm-control-v1/candidate-manifest.json').read_text())['new_kext_files']);assert files(V/'EFI')==expected
backup=ROOT/'backup/EFI'
if not backup.exists():shutil.copytree(V/'EFI',backup,copy_function=shutil.copyfile)
assert files(backup)==expected
original=(backup/'OC/config.plist').read_bytes();assert hashlib.sha256(original).hexdigest()=='2c7f03cfe0b5c0ae12dd42e3aad6d5b100759a9f0927fe867597ed3010065064'
baseline={'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'partition_uuid':partition,'efi_manifest':expected,'regular_files':len(expected)};(ROOT/'checks/baseline.json').write_text(json.dumps(baseline,indent=2)+'\n')
before=plistlib.loads(original);after=copy.deepcopy(before);release='25.6.0';assert subprocess.run(['uname','-r'],capture_output=True,text=True,check=True).stdout.strip()==release
patch={'Arch':'x86_64','Base':'__ZN8AppleRTC14setAlarmEnableEj','Comment':'ASUS RTCTraceControl v1: omit only native late1F recorder call; original wake-alarm branch retained','Count':1,'Enabled':True,'Find':bytes.fromhex(verification['patch_find']),'Identifier':'com.apple.driver.AppleRTC','Limit':0x220,'Mask':b'','MaxKernel':release,'MinKernel':release,'Replace':bytes.fromhex(verification['patch_replace']),'ReplaceMask':b'','Skip':0}
after['Kernel']['Patch'].append(patch);after['Kernel']['Add'].append({'Arch':'x86_64','BundlePath':'ASUSRTCTraceCheck.kext','Comment':'Read-only code/UUID/checksum inspector; no RTC IO or PM hooks','Enabled':True,'ExecutablePath':'Contents/MacOS/ASUSRTCTraceCheck','MinKernel':release,'MaxKernel':release,'PlistPath':'Contents/Info.plist'});old_args=before['NVRAM']['Add'][GUID]['boot-args'];assert '-asusrtctracecheck' not in old_args;after['NVRAM']['Add'][GUID]['boot-args']=old_args.rstrip()+' -asusrtctracecheck'
undo=copy.deepcopy(after);undo['Kernel']['Patch'].pop();undo['Kernel']['Add'].pop();undo['NVRAM']['Add'][GUID]['boot-args']=old_args;assert undo==before
short=case['case_uuid'].replace('-','')[:12];package=ROOT/'export'/('ASUS-RTCTraceControl-v1-'+short);package.mkdir(parents=True)
(package/'candidate-config.plist').write_bytes(plistlib.dumps(after));(package/'rollback-config.plist').write_bytes(original);shutil.copytree(ROOT/'build/ASUSRTCTraceCheck.kext',package/'ASUSRTCTraceCheck.kext');shutil.copyfile(ROOT/'README.md',package/'README.md');shutil.copyfile(ROOT/'case.json',package/'case.json')
sources=package/'source';sources.mkdir()
for name in ('Inspector.cpp','Case.h','build.py','verify.py','control.py','host_common.py','prepare.py'):shutil.copyfile(ROOT/name,sources/name)
checks=package/'checks';checks.mkdir()
for name in ('verification.json','host-core-result.txt','patched-function.asm'):shutil.copyfile(ROOT/'checks'/name,checks/name)
shutil.copyfile(ROOT.parent/'stage-journal-v3/checks/actual-lilu-abi.json',checks/'actual-lilu-abi.json')
(package/'config.diff').write_text(''.join(difflib.unified_diff(original.decode().splitlines(True),(package/'candidate-config.plist').read_text().splitlines(True),fromfile='original-config.plist',tofile='candidate-config.plist')))
validator=ROOT.parent/'capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate';validation=[]
for name in ('rollback-config.plist','candidate-config.plist'):
 p=subprocess.run([str(validator),str(package/name)],capture_output=True,text=True);text=p.stdout+p.stderr;(package/(name+'.ocvalidate.txt')).write_text(text);normalized=re.sub(r'in \d+ ms\.','in <elapsed> ms.',text.replace(str(package/name),'<config>'));validation.append({'status':p.returncode,'text':normalized})
assert validation[0]==validation[1],'new validator finding'
manifest={'case_uuid':case['case_uuid'],'package':str(package),'partition_uuid':partition,'module_uuid':build['module_uuid'],'module_sha256':build['module_sha256'],'native_kernel_uuid':'1291D44A-C0CD-3AC7-A9E4-CA2749B33959','native_rtc_uuid':'0774141D-5C4D-3358-9664-E597F882147A','baseline_ng_uuid':'784060C7-220C-3635-81E9-9C359651EDD8','baseline_lilu_uuid':'38ACFA46-F60C-3795-B868-EF32F98C78ED','baseline_config_sha256':hashlib.sha256(original).hexdigest(),'candidate_config_sha256':digest(package/'candidate-config.plist'),'baseline_regular_files':len(expected),'new_kext_files':{'OC/Kexts/ASUSRTCTraceCheck.kext/'+name:value for name,value in files(package/'ASUSRTCTraceCheck.kext').items()},'rescue_config_file':'ASUS-RT1-'+short+'-rollback-config.plist','package_files':files(package),'semantic_changes':['one exact native late1F recorder call NOP Kernel/Patch','one read-only inspector Kernel/Add','one inspector boot argument'],'native_1F_call_unchanged':False,'late_alarm_branch_unchanged':True,'diagnostic_phase_boundary_changed':True,'other_config_semantics_unchanged':True,'NG_BCS_UI_D13TC2_GGTT_NVRAM_fix_files_unchanged':True,'validator_results_identical':True,'validator_full_pass':validation[0]['status']==0,'validator_version':'1.0.7; actual OpenCore version not fully established','installed':False,'hardware_qualified':False,'sleep_authorized':False,'power_actions':[]}
serialized=json.dumps(manifest,ensure_ascii=False,indent=2)+'\n';(ROOT/'candidate-manifest.json').write_text(serialized);(package/'candidate-manifest.json').write_text(serialized)
archive=package.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
 for file in sorted(package.rglob('*')):
  if file.is_file():z.write(file,file.relative_to(package.parent))
result={'package':str(package),'archive':str(archive),'archive_sha256':digest(archive),'package_files':len(manifest['package_files'])+1,'module_uuid':build['module_uuid'],'candidate_config_sha256':manifest['candidate_config_sha256'],'backup_files':len(expected),'installed':False,'power_actions':[]};(ROOT/'package-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
