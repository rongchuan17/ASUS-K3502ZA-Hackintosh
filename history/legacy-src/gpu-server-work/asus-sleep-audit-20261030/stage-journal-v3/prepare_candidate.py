"""Package the complete reviewed ordinary-startup candidate. Workspace writes only."""
from pathlib import Path
import copy
import difflib
import hashlib
import json
import plistlib
import re
import shutil
import subprocess
import zipfile
from host_common import files,digest

ROOT=Path(__file__).resolve().parent
case=json.loads((ROOT/'case.json').read_text());baseline=json.loads((ROOT/'checks/baseline.json').read_text())
audit=json.loads((ROOT/'build-audit.json').read_text());checks=json.loads((ROOT/'checks/all-checks.json').read_text())
assert len(checks)==9 and all(row['status']==0 for row in checks)
assert files(ROOT/'backup/EFI')==baseline['efi_manifest']==files(Path('/Volumes/OC/EFI'))
release=subprocess.run(['uname','-r'],capture_output=True,text=True,check=True).stdout.strip();assert release=='25.6.0'
original=(ROOT/'backup/EFI/OC/config.plist').read_bytes();before=plistlib.loads(original);after=copy.deepcopy(before)
assert not any(row.get('BundlePath')=='ASUSStageJournal.kext' for row in after['Kernel']['Add'])
row={'Arch':'x86_64','BundlePath':'ASUSStageJournal.kext','Comment':'Independent stage journal v3; unarmed ordinary startup qualification',
     'Enabled':True,'ExecutablePath':'Contents/MacOS/ASUSStageJournal','MinKernel':release,'MaxKernel':release,'PlistPath':'Contents/Info.plist'}
after['Kernel']['Add'].append(row);guid='7C436110-AB2A-4BBB-A880-FE41995C9F82';args=before['NVRAM']['Add'][guid]['boot-args']
assert '-asusstagejournal' not in args and '-asusjournalqual' not in args
after['NVRAM']['Add'][guid]['boot-args']=args.rstrip()+' -asusstagejournal'
check=copy.deepcopy(after);check['Kernel']['Add'].pop();check['NVRAM']['Add'][guid]['boot-args']=args;assert check==before
short=case['case_uuid'].replace('-','')[:12]
package=ROOT/'export'/('ASUS-StageJournal-v3-'+short);package.mkdir(parents=True)
(package/'candidate-config.plist').write_bytes(plistlib.dumps(after));(package/'rollback-config.plist').write_bytes(original)
shutil.copytree(ROOT/'build/ASUSStageJournal.kext',package/'ASUSStageJournal.kext')
tools=package/'usb-tools';tools.mkdir();shutil.copyfile(ROOT/'build/AsusStageJournalRead.efi',tools/'AsusStageJournalRead.efi')
for name in ('case.json','decode.py'):shutil.copyfile(ROOT/name,tools/name)
(tools/'README.txt').write_text('ASUS stage journal v3. No UEFI Seed. Do not run the reader during ordinary-startup qualification. Only use after a separately approved capture/reset route. Run once, preserve every STOP and output, then return to the baseline OS. Input=144 bytes, report=4344 bytes. Do not overwrite evidence.\n')
for name in ('README.md','case.json','build-audit.json'):shutil.copyfile(ROOT/name,package/name)
sources=package/'source';sources.mkdir()
names=['JournalAPI.h','Journal.c','ReaderCore.h','Export.c','Reader.c','Observer.cpp','KernelCase.h','case.h','case.json',
       'NativeContracts.hpp','qual_core.h','build.py','checks.py','audit_build.py','decode.py','host_common.py','collect_baseline.py',
       'collect_startup.py','install_candidate.py','restore_config.py','archive_reader.py','prepare_candidate.py','test_core.c','test_decode.py',
       'test_reader_app.c','test_wrappers.cpp','test_collect.py']
for name in names:shutil.copyfile(ROOT/name,sources/name)
copied=package/'checks';copied.mkdir()
for name in ('all-checks.json','actual-lilu-abi.json','actual-lilu-route-selected.asm','actual-lilu-load-kinfo.asm'):
    shutil.copyfile(ROOT/'checks'/name,copied/name)
(package/'config.diff').write_text(''.join(difflib.unified_diff(original.decode().splitlines(True),
    (package/'candidate-config.plist').read_text().splitlines(True),fromfile='baseline-config.plist',tofile='candidate-config.plist')))
validator=ROOT.parent/'capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'
results=[]
for name in ('rollback-config.plist','candidate-config.plist'):
    r=subprocess.run([str(validator),str(package/name)],capture_output=True,text=True)
    text=r.stdout+r.stderr;(package/(name+'.ocvalidate.txt')).write_text(text)
    normal=re.sub(r'in \d+ ms\.', 'in <elapsed> ms.',text.replace(str(package/name),'<config>'))
    results.append({'status':r.returncode,'text':normal})
assert results[0]==results[1],'validator findings changed; stop'
new={'OC/Kexts/ASUSStageJournal.kext/'+name:value for name,value in files(package/'ASUSStageJournal.kext').items()}
manifest={'case_uuid':case['case_uuid'],'package':str(package),'partition_uuid':baseline['partition_uuid'],
          'module_uuid':audit['module_uuid'],'module_sha256':audit['module_sha256'],'reader_sha256':audit['reader_sha256'],
          'native_kernel_uuid':'1291D44A-C0CD-3AC7-A9E4-CA2749B33959','baseline_ng_uuid':baseline['loaded_ng_uuid'],
          'baseline_config_sha256':hashlib.sha256(original).hexdigest(),'candidate_config_sha256':digest(package/'candidate-config.plist'),
          'baseline_ng_sha256':baseline['efi_manifest']['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'],
          'baseline_lilu_sha256':baseline['efi_manifest']['OC/Kexts/Lilu.kext/Contents/MacOS/Lilu'],
          'new_kext_files':new,'usb_tools_directory':package.name,'rescue_config_file':'ASUS-SJ3-'+short+'-rollback-config.plist',
          'baseline_snapshot':str(ROOT/'backup/EFI'),'baseline_regular_files':len(baseline['efi_manifest']),
          'package_files':files(package),'config_semantic_changes':['one Kernel/Add row','one -asusstagejournal boot argument'],
          'other_config_semantics_unchanged':True,'native_forward_hook_entries':8,'default_armed':False,
          'ordinary_startup_manual_restarts_requested':1,'ordinary_startup_workflow_includes_input_save_and_config_rollback':True,
          'validator_version':'1.0.7; installed OpenCore version still not fully established','validator_results_identical':True,
          'validator_full_pass':results[0]['status']==0,'darwin_constraint':release,'installation_authorized':False,
          'installed':False,'hardware_qualified':False,'sleep_authorized':False,'arm_actions':[],'power_actions':[],
          'approval_scope_required':'Install this exact standalone diagnostic/config/reader and root rollback config; one user-manual ordinary boot directly to macOS; after identity/mapping/routes and daily-function qualification, save input and restore disk baseline config. No arming, sleep, or second power action.'}
serialized=json.dumps(manifest,ensure_ascii=False,indent=2)+'\n'
(ROOT/'candidate-manifest.json').write_text(serialized);(package/'candidate-manifest.json').write_text(serialized)
archive=package.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for p in sorted(package.rglob('*')):
        if p.is_file():z.write(p,p.relative_to(package.parent))
record={'package':str(package),'archive':str(archive),'archive_sha256':digest(archive),'package_files':len(manifest['package_files'])+1,
        'module_uuid':manifest['module_uuid'],'validator_full_pass':manifest['validator_full_pass'],'installed':False,
        'hardware_qualified':False,'sleep_authorized':False,'power_actions':[]}
(ROOT/'package-result.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');print(json.dumps(record,ensure_ascii=False))
