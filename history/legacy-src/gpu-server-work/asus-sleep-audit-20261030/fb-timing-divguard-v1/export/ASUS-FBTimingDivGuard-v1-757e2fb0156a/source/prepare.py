"""Build reviewable package and content-verified backup. Never writes physical EFI."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import copy,difflib,json,plistlib,re,shutil,subprocess,zipfile
from host_common import files,digest,verify_volume
ROOT=Path(__file__).resolve().parent;V=Path('/Volumes/OC');GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
case=json.loads((ROOT/'case.json').read_text());build=json.loads((ROOT/'candidate-build/result.json').read_text())
assert json.loads((ROOT/'checks/baseline-reproduction.json').read_text())['all_sections_equal']
assert json.loads((ROOT/'checks/host-result.json').read_text())['actual_machine_code_executions']==50141
assert json.loads((ROOT/'checks/build-verification.json').read_text())['production_status_core_sanitizers_passed']
partition='44850DE5-5A93-43B2-AAC9-C455AF6047E4';verify_volume(partition)
prior=ROOT.parent/'rtc-trace-control-v1';after=Path((prior/'latest-outcome.txt').read_text().strip());baseline=json.loads((after/'efi-manifest.json').read_text());assert files(V/'EFI')==baseline
assert baseline['OC/config.plist']=='2c7f03cfe0b5c0ae12dd42e3aad6d5b100759a9f0927fe867597ed3010065064'
assert baseline['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen']=='c713ad4dc4a366e69804a63de8ba30cf631610c1a979c252f8fc3c3219d2c411'
backup=ROOT/'backup/EFI';backup.parent.mkdir();shutil.copytree(V/'EFI',backup,copy_function=shutil.copyfile);assert files(backup)==baseline
(ROOT/'checks/baseline.json').write_text(json.dumps({'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'efi_manifest':baseline,'regular_files':len(baseline),'partition_uuid':partition},indent=2)+'\n')
original=(backup/'OC/config.plist').read_bytes();cfg=plistlib.loads(original);candidate=copy.deepcopy(cfg);oldargs=cfg['NVRAM']['Add'][GUID]['boot-args'];assert '-ngreenasusfbtdivguard' not in oldargs;candidate['NVRAM']['Add'][GUID]['boot-args']=oldargs.rstrip()+' -ngreenasusfbtdivguard';undo=copy.deepcopy(candidate);undo['NVRAM']['Add'][GUID]['boot-args']=oldargs;assert undo==cfg
short=case['case_uuid'].replace('-','')[:12];package=ROOT/'export'/('ASUS-FBTimingDivGuard-v1-'+short);package.mkdir(parents=True)
(package/'candidate-config.plist').write_bytes(plistlib.dumps(candidate));(package/'rollback-config.plist').write_bytes(original);shutil.copytree(Path(build['kext']),package/'NootedGreen.kext',copy_function=shutil.copyfile);shutil.copytree(backup/'OC/Kexts/NootedGreen.kext',package/'rollback/NootedGreen.kext',copy_function=shutil.copyfile)
assert digest(package/'NootedGreen.kext/Contents/Info.plist')==baseline['OC/Kexts/NootedGreen.kext/Contents/Info.plist'];assert digest(package/'NootedGreen.kext/Contents/_CodeSignature/CodeResources')==baseline['OC/Kexts/NootedGreen.kext/Contents/_CodeSignature/CodeResources']
changes={'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen':digest(package/'NootedGreen.kext/Contents/MacOS/NootedGreen'),'OC/config.plist':digest(package/'candidate-config.plist')}
rescue='ASUS-FT1-'+short;commands='cp \\'+rescue+'\\OC\\config.plist \\EFI\\OC\\config.plist\ncp \\'+rescue+'\\OC\\Kexts\\NootedGreen.kext\\Contents\\MacOS\\NootedGreen \\EFI\\OC\\Kexts\\NootedGreen.kext\\Contents\\MacOS\\NootedGreen\n';(package/'rollback-commands.txt').write_text(commands)
for name in ('README.md','case.json','source.diff'):shutil.copyfile(ROOT/name,package/name)
(package/'config.diff').write_text(''.join(difflib.unified_diff(original.decode().splitlines(True),(package/'candidate-config.plist').read_text().splitlines(True),fromfile='baseline-config.plist',tofile='candidate-config.plist')))
shutil.copytree(ROOT/'project/src/NootedGreen',package/'source/NootedGreen')
for name in ('build.py','control.py','host_common.py','prepare.py'):shutil.copyfile(ROOT/name,package/'source'/name)
(package/'checks').mkdir()
for name in ('baseline-reproduction.json','source-verification.json','host-result.json','build-verification.json','status-core-result.txt','profile-counter.json','patched-function.asm'):
    shutil.copyfile(ROOT/'checks'/name,package/'checks'/name)
for name in ('test-guard.cpp','execute-guard.S','status-core.cpp'):shutil.copyfile(ROOT/'checks'/name,package/'checks'/name)
validator=ROOT.parent/'capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate';validation=[]
for name in ('rollback-config.plist','candidate-config.plist'):
    p=subprocess.run([str(validator),str(package/name)],capture_output=True,text=True);text=p.stdout+p.stderr;(package/(name+'.ocvalidate.txt')).write_text(text);validation.append((p.returncode,re.sub(r'in \d+ ms\.','in <elapsed> ms.',text.replace(str(package/name),'<config>'))))
assert validation[0]==validation[1]
manifest={'case_uuid':case['case_uuid'],'package':str(package),'partition_uuid':partition,'kernel_uuid':'1291D44A-C0CD-3AC7-A9E4-CA2749B33959','rtc_uuid':'0774141D-5C4D-3358-9664-E597F882147A','lilu_uuid':'38ACFA46-F60C-3795-B868-EF32F98C78ED','fb_uuid':'B96A8448-9D17-3F78-B76D-15A0B359A9A0','baseline_ng_uuid':'784060C7-220C-3635-81E9-9C359651EDD8','candidate_ng_uuid':build['module_uuid'],'candidate_ng_sha256':changes['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'],'baseline_config_sha256':baseline['OC/config.plist'],'candidate_config_sha256':changes['OC/config.plist'],'changed_files':changes,'package_target_sources':{'OC/config.plist':'candidate-config.plist','OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen':'NootedGreen.kext/Contents/MacOS/NootedGreen'},'rescue_directory':rescue,'baseline_regular_files':len(baseline),'package_files':files(package),'configuration_only_change':'one guard opt-in boot argument','original_six_fix_logic_preserved':True,'system_driver_writes':[],'validator_findings_identical':True,'validator_full_pass':validation[0][0]==0,'installed':False,'hardware_qualified':False,'installation_authorized':False,'sleep_authorized':False,'power_actions':[]}
text=json.dumps(manifest,ensure_ascii=False,indent=2)+'\n';(ROOT/'candidate-manifest.json').write_text(text);(package/'candidate-manifest.json').write_text(text)
archive=package.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for file in sorted(package.rglob('*')):
        if file.is_file():z.write(file,file.relative_to(package.parent))
result={'package':str(package),'archive':str(archive),'archive_sha256':digest(archive),'package_files':len(manifest['package_files'])+1,'candidate_ng_uuid':build['module_uuid'],'candidate_ng_sha256':manifest['candidate_ng_sha256'],'candidate_config_sha256':manifest['candidate_config_sha256'],'backup_files':len(baseline),'physical_existing_files_to_change':list(changes),'installed':False,'power_actions':[]};(ROOT/'package-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
