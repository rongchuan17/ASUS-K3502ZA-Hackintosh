"""Deploy the checked opt-in diagnostic, with full current EFI backup/rollback.
No reboot, NVRAM command, GPUBundles change, or process control.
"""
from pathlib import Path
import datetime
import hashlib
import json
import os
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
EFI = Path('/Volumes/OC/EFI')
BINARY = 'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
CONFIG = 'OC/config.plist'
GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
ARG = '-ngreenasusuitrace'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def manifest(path):
    return {str(p.relative_to(path)):digest(p) for p in sorted(path.rglob('*')) if p.is_file()}

def replace(source,target):
    temporary=target.with_name('.'+target.name+'.ui-timeout-staging')
    if temporary.exists(): raise RuntimeError(f'Unexpected staging file {temporary}')
    try:
        shutil.copyfile(source,temporary)
        assert digest(source)==digest(temporary)
        with temporary.open('rb') as f: os.fsync(f.fileno())
        os.replace(temporary,target)
    finally:
        if temporary.exists(): temporary.unlink()

def main():
    volume=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist','/Volumes/OC']))
    assert volume['MountPoint']=='/Volumes/OC' and volume['VolumeName']=='OC'
    assert volume['DeviceIdentifier']=='disk2s4' and volume['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4'
    assert EFI.is_dir()
    before=manifest(EFI)
    assert before[BINARY]=='0c113eb5d250dddd11acd2cffa94cfc4b3b13aeeb42e6e9c17bf673fe65807df', 'Running v9 baseline changed'
    candidate=ROOT/'candidate/build/NootedGreen.kext'
    subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(candidate)],check=True)
    assert '784060C7-220C-3635-81E9-9C359651EDD8' in subprocess.check_output(
        ['/usr/bin/dwarfdump','--uuid',str(candidate/'Contents/MacOS/NootedGreen')],text=True)
    for f in candidate.rglob('*'):
        if f.is_file() and str(f.relative_to(candidate))!='Contents/MacOS/NootedGreen':
            assert f.read_bytes()==(EFI/'OC/Kexts/NootedGreen.kext'/f.relative_to(candidate)).read_bytes()
    deployment=ROOT/('deploy-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    stage=deployment/'stage'; stage.mkdir(parents=True)
    config=plistlib.loads((EFI/CONFIG).read_bytes())
    args=config['NVRAM']['Add'][GUID]['boot-args']
    assert ARG not in args.split()
    assert '-disablegfxfirmware' in args.split() and '-ngreenasusbcslegacy' in args.split()
    updated=plistlib.loads((EFI/CONFIG).read_bytes())
    updated['NVRAM']['Add'][GUID]['boot-args']=args.rstrip()+' '+ARG+' '
    (stage/'config.plist').write_bytes(plistlib.dumps(updated,sort_keys=False))
    verify=plistlib.loads((stage/'config.plist').read_bytes())
    verify['NVRAM']['Add'][GUID]['boot-args']=args
    assert verify==config, 'Unexpected configuration change'
    subprocess.run(['/usr/bin/plutil','-lint',str(stage/'config.plist')],check=True)
    shutil.copytree(candidate,stage/'NootedGreen.kext')
    # FAT file flags cannot all be reapplied on this workspace filesystem.
    # Back up every file's bytes and verify the complete SHA256 manifest.
    shutil.copytree(EFI,deployment/'backup/EFI',copy_function=shutil.copyfile)
    assert manifest(EFI)==before and manifest(deployment/'backup/EFI')==before, 'EFI changed during backup'
    gpu_before=manifest(Path('/Library/GPUBundles'))
    plan={'efi_root':str(EFI),'volume_uuid':volume['DiskUUID'],'before_manifest':before,
          'gpu_bundles_manifest':gpu_before,'config_change':'append '+ARG,
          'candidate_uuid':'784060C7-220C-3635-81E9-9C359651EDD8',
          'candidate_sha256':digest(stage/'NootedGreen.kext/Contents/MacOS/NootedGreen'),
          'config_sha256':digest(stage/'config.plist'),'backup':str(deployment/'backup/EFI')}
    (deployment/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n')
    changed=[]
    try:
        assert manifest(EFI)==before, 'EFI changed after preparation'
        for source,relative in [(stage/'NootedGreen.kext/Contents/MacOS/NootedGreen',BINARY),(stage/'config.plist',CONFIG)]:
            changed.append(relative); replace(source,EFI/relative)
        expected=dict(before);expected[BINARY]=plan['candidate_sha256'];expected[CONFIG]=plan['config_sha256']
        assert manifest(EFI)==expected,'Unexpected EFI differences'
        subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(EFI/'OC/Kexts/NootedGreen.kext')],check=True)
        subprocess.run(['/usr/bin/plutil','-lint',str(EFI/CONFIG)],check=True)
        assert manifest(Path('/Library/GPUBundles'))==gpu_before
    except BaseException:
        for relative in reversed(changed): replace(deployment/'backup/EFI'/relative,EFI/relative)
        assert manifest(EFI)==before,'Automatic rollback verification failed'
        raise
    result={'status':'diagnostic_deployed_to_disk','runtime_validated':False,'reboot_performed':False,
            'backup_file_count':len(before),'backup':plan['backup'],'deployment':str(deployment),
            'changed_files':changed,'candidate_uuid':plan['candidate_uuid'],'candidate_sha256':plan['candidate_sha256'],
            'config_sha256':plan['config_sha256'],'gpu_bundles_unchanged':True,'after_manifest':expected}
    (deployment/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    (ROOT/'deployment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='after_manifest'},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
