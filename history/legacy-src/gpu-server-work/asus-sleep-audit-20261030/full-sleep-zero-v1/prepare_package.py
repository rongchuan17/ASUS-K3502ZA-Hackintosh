from pathlib import Path
import copy,hashlib,json,plistlib,shutil,subprocess,zipfile,re
p=Path(__file__).resolve().parent
audit=p.parent
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def files(root):return {str(f.relative_to(root)):sha(f) for f in sorted(root.rglob('*')) if f.is_file()}
base=Path((audit/'actual-gpu-power-route-20261102/latest-current-baseline.txt').read_text().strip())
expected=json.loads((base/'backup-manifest.json').read_text())
volume=Path('/Volumes/OC/EFI')
assert files(volume)==expected
build=json.loads((p/'candidate-build/result.json').read_text())
assert build['module_uuid']=='C1735B15-A0E8-301B-8871-B276B1055FCC'
new=Path(build['kext'])/'Contents/MacOS/NootedGreen'
assert sha(new)==build['sha256']=='ecc90272b2234352de81e4071c6fa478f77d1e54c5027cbf20a7695e94ba1596'
assert (Path(build['kext'])/'Contents/Info.plist').read_bytes()==(volume/'OC/Kexts/NootedGreen.kext/Contents/Info.plist').read_bytes()
case=json.loads((p/'case.json').read_text())
package=p/'review-package';package.mkdir(exist_ok=False)
paths=['OC/config.plist','OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen']
for name in paths:
    dest=package/'rollback'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(volume/name,dest)
cfg=plistlib.loads((volume/'OC/config.plist').read_bytes());candidate=copy.deepcopy(cfg)
guid='7C436110-AB2A-4BBB-A880-FE41995C9F82'
args=cfg['NVRAM']['Add'][guid]['boot-args']
assert '-ngreenasusfullsleep' not in args.split()
assert '-ngreenxefix' in args.split() and '-ngreenfbdpms' not in args.split()
candidate['NVRAM']['Add'][guid]['boot-args']=args.rstrip()+' -ngreenasusfullsleep'
assert candidate['Kernel']==cfg['Kernel']
assert any(e.get('BundlePath')=='AsusK35FanControl.kext' and e.get('Enabled') for e in candidate['Kernel']['Add'])
def diff(a,b,path=''):
    if type(a)!=type(b):return [path]
    if isinstance(a,dict):
        out=[]
        for key in a.keys()|b.keys():
            out+=diff(a.get(key),b.get(key),path+'/'+key)
        return out
    if isinstance(a,list):return [] if a==b else [path]
    return [] if a==b else [path]
delta=diff(cfg,candidate)
assert delta==['/NVRAM/Add/'+guid+'/boot-args']
for name in paths:(package/'candidate'/name).parent.mkdir(parents=True,exist_ok=True)
(package/'candidate/OC/config.plist').write_bytes(plistlib.dumps(candidate,sort_keys=False))
shutil.copyfile(new,package/'candidate'/paths[1])
assert (package/'rollback/OC/config.plist').read_bytes()==(volume/'OC/config.plist').read_bytes()
validator=audit/'capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'
validation=[]
for name in ['rollback','candidate']:
    result=subprocess.run([str(validator),str(package/name/'OC/config.plist')],capture_output=True,text=True)
    (p/('ocvalidate-'+name+'.txt')).write_text(result.stdout+result.stderr)
    text=(result.stdout+result.stderr).replace(str(package/name/'OC/config.plist'),'CONFIG')
    text=re.sub(r'in \d+ (?:ms|milliseconds)','in TIME ms',text)
    validation.append({'returncode':result.returncode,'normalized':text})
assert validation[0]==validation[1], 'New validator differences require review'
tools=package/'tools';tools.mkdir();shutil.copyfile(p/'s2-recorder',tools/'s2-recorder');shutil.copyfile(p/'s2-recorder.cpp',tools/'s2-recorder.cpp')
for name in ['source.diff','source-verification.json','host-verification.json','native-plan-verification.json','recorder-qualification.json']:
    shutil.copyfile(p/name,package/name)
shutil.copytree(p/'project',package/'source/project')
shutil.copyfile(p/'build.py',package/'source/build.py')
manifest={'case_uuid':case['case_uuid'],'partition_uuid':'44850DE5-5A93-43B2-AAC9-C455AF6047E4',
    'candidate_ng_uuid':build['module_uuid'],'candidate_ng_sha256':sha(new),
    'baseline_ng_uuid':case['base_ng_uuid'],'changed_existing_files':paths,
    'candidate_files':files(package/'candidate'),'rollback_files':files(package/'rollback'),
    'baseline_EFI_regular_files':len(expected),'config_semantic_delta':delta,
    'added_boot_argument':'-ngreenasusfullsleep','boot_args_deleted_by_existing_config':
        'boot-args' in cfg['NVRAM']['Delete'][guid],
    'fan_Kernel_entries_preserved':True,'original_six_repair_source_preserved':True,
    'divide_guard_source_preserved':True,'GGTT_worker_source_unchanged':True,
    'new_entry_hooks':False,'new_kernel_imports':[],
    'candidate_fullsleep_status_expected':[1,32,1,1,1,1,1,0],
    'existing_timing_guard_expected':[1,32,1,1,1,1,0,0],
    'validator_version':'1.0.7','validator_baseline_candidate_identical':True,
    'validator_full_pass':validation[0]['returncode']==0,
    'matching_installed_OpenCore_version_verified':False,
    'rescue_directory':'ASUS-FS0-'+case['case_uuid'].replace('-','')[:12],
    'installation_authorized':False,'installed':False,'startup_qualified':False,
    'sleep_authorized':False,'sleep_fixed':False,'physical_EFI_writes':[],'power_actions':[]}
(p/'candidate-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
(package/'candidate-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps({'candidate_uuid':build['module_uuid'],'files_to_replace':2,'config_delta_fields':1,
    'fan_preserved':True,'validator_identical':True,'validator_full_pass':manifest['validator_full_pass'],'installed':False}))
