"""Prepare reviewable candidate/config/rollback in the workspace, never install."""
from pathlib import Path
import copy
import difflib
import hashlib
import json
import plistlib
import shutil
import subprocess
import zipfile
import re

ROOT=Path(__file__).resolve().parent
baseline=json.loads((ROOT/'checks/baseline.json').read_text());audit=json.loads((ROOT/'build-audit.json').read_text());case=json.loads((ROOT/'case.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
if files(Path(baseline['local_backup']))!=baseline['efi_manifest'] or files(Path('/Volumes/OC/EFI'))!=baseline['efi_manifest']:
    raise SystemExit('baseline snapshot no longer matches')
for name in ('proof','core','reader-entry'):
    if not json.loads((ROOT/f'checks/{name}.json').read_text())['passed']:raise SystemExit('host checks incomplete')
for name in ('decoder','collector'):
    if '\nOK\n' not in (ROOT/f'checks/{name}.stderr.txt').read_text():raise SystemExit('Python checks incomplete')
release=subprocess.run(['uname','-r'],capture_output=True,text=True,check=True).stdout.strip()
kernel_uuid=subprocess.run(['dwarfdump','--uuid','/System/Library/Kernels/kernel'],capture_output=True,text=True,check=True).stdout
if '1291D44A-C0CD-3AC7-A9E4-CA2749B33959' not in kernel_uuid:raise SystemExit('native kernel identity changed')
original=(ROOT/'backup/EFI/OC/config.plist').read_bytes();before=plistlib.loads(original);after=copy.deepcopy(before)
if any(e.get('BundlePath')=='ASUSJournalWrite.kext' for e in after['Kernel']['Add']):raise SystemExit('journal already configured')
row={'Arch':'x86_64','BundlePath':'ASUSJournalWrite.kext','Comment':'Kernel-owned page startup proof only; no PM hooks','Enabled':True,
     'ExecutablePath':'Contents/MacOS/ASUSJournalWrite','MaxKernel':release,'MinKernel':release,'PlistPath':'Contents/Info.plist'}
after['Kernel']['Add'].append(row)
guid='7C436110-AB2A-4BBB-A880-FE41995C9F82';args=after['NVRAM']['Add'][guid]['boot-args']
if '-asusjournalqual' in args:raise SystemExit('qualification arg already present')
after['NVRAM']['Add'][guid]['boot-args']=args.rstrip()+' -asusjournalqual'
check=copy.deepcopy(after);check['Kernel']['Add'].pop();check['NVRAM']['Add'][guid]['boot-args']=args
assert check==before
package=ROOT/'export'/('ASUS-KernelJournalQual-v1-'+case['case_uuid'].replace('-','')[:12])
package.mkdir(parents=True)
(package/'candidate-config.plist').write_bytes(plistlib.dumps(after))
(package/'rollback-config.plist').write_bytes(original)
shutil.copytree(ROOT/'build/ASUSJournalWrite.kext',package/'ASUSJournalWrite.kext')
(package/'usb-tools').mkdir();shutil.copy2(ROOT/'build/AsusKernelJournalRead.efi',package/'usb-tools')
for name in ('case.json','decode_result.py'):shutil.copy2(ROOT/name,package/'usb-tools')
(package/'usb-tools/README.txt').write_text('Kernel-owned page qualification. No UEFI Seed. After the approved writer boot, metadata collection and disk config rollback, run AsusKernelJournalRead.efi ONCE after a user-manual normal restart. No sleep. Preserve STOP and output. See the full local README.\n')
for name in ('README.md','case.json','build-audit.json'):shutil.copy2(ROOT/name,package)
(package/'source').mkdir()
for name in ('Writer.cpp','Proof.c','ProofAPI.h','KernelCase.h','qual_core.h','Reader.c','case.h','case.json','build.py','prepare_case.py','collect_writer.py','install_candidate.py','test_proof.c','test_core.c','test_reader_app.c','test_collect.py','test_decoder.py','decode_result.py','audit_build.py','prepare_candidate.py'):
    shutil.copy2(ROOT/name,package/'source')
diff=''.join(difflib.unified_diff(original.decode().splitlines(True),(package/'candidate-config.plist').read_text().splitlines(True),fromfile='baseline-config.plist',tofile='candidate-config.plist'))
(package/'config.diff').write_text(diff)
validator=ROOT.parent/'capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'
validation=[]
for name in ('rollback-config.plist','candidate-config.plist'):
    r=subprocess.run([str(validator),str(package/name)],capture_output=True,text=True)
    text=(r.stdout+r.stderr).replace(str(package/name),'<config>')
    text=re.sub(r'in \d+ ms\.', 'in <elapsed> ms.', text)
    validation.append({'status':r.returncode,'text':text})
    (package/(name+'.ocvalidate.txt')).write_text(r.stdout+r.stderr)
assert validation[0]==validation[1], 'validator issues changed; stop candidate preparation'
new_files={'OC/Kexts/ASUSJournalWrite.kext/'+name:hashvalue for name,hashvalue in files(package/'ASUSJournalWrite.kext').items()}
manifest={'case_uuid':case['case_uuid'],'package':str(package),'partition_uuid':baseline['partition_uuid'],'writer_uuid':audit['module_uuid'],
          'baseline_ng_uuid':baseline['loaded_ng_uuid'],'baseline_config_sha256':hashlib.sha256(original).hexdigest(),
          'baseline_ng_sha256':baseline['efi_manifest']['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'],
          'candidate_config_sha256':sha(package/'candidate-config.plist'),'new_kext_files':new_files,
          'usb_tools_directory':package.name,'package_files':files(package),'baseline_snapshot':baseline['local_backup'],
          'config_semantic_changes':['Kernel/Add appended one ASUSJournalWrite row','NVRAM boot-args appended -asusjournalqual'],
          'other_config_semantics_unchanged':True,'existing_efi_files_to_replace':['OC/config.plist'],
          'validator_version':'1.0.7; actual OpenCore version still not fully established','validator_results_identical':True,
          'validator_full_pass':validation[0]['status']==0,'darwin_constraint':release,'hardware_qualified':False,
          'pm_hooks_installed':False,'ordinary_restarts_needed':2,'sleep_tests':0,
          'approval_scope_required':'Install standalone writer+config+reader; after first approved normal boot verify metadata/functions, save descriptor and restore original disk config before second user-manual normal restart to reader.',
          'installation_authorized':False,'power_actions':[],'physical_writes':[]}
(ROOT/'candidate-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
(package/'candidate-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
archive=package.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for p in sorted(package.rglob('*')):
        if p.is_file():z.write(p,p.relative_to(package.parent))
print(json.dumps({'package':str(package),'archive':str(archive),'archive_sha256':sha(archive),'new_kext_files':len(new_files),
                  'validator_identical_existing_issues':True,'validator_full_pass':manifest['validator_full_pass'],'hardware_qualified':False},ensure_ascii=False))
