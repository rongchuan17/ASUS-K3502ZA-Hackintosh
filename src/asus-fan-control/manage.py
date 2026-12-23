#!/usr/bin/env python3
"""Scoped EFI transaction. Default check is read-only. Install needs explicit mode."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess

BASE=Path(__file__).resolve().parent
RELEASE=BASE/'release'
VOLUME=Path('/Volumes/OC')
EFI=VOLUME/'EFI'
NAME='AsusK35FanControl.kext'

def sha(b):return hashlib.sha256(b).hexdigest()
def require(condition,message):
    if not condition:raise RuntimeError(message)
def manifest(root):
    return {str(p.relative_to(root)):sha(p.read_bytes())
            for p in sorted(root.rglob('*')) if p.is_file()}
def atomic(path,data):
    temporary=path.with_name('.'+path.name+'.asusfan-tmp')
    if temporary.exists():raise RuntimeError('Temporary path already exists; investigate it first.')
    with temporary.open('xb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(temporary,path)
def identity():
    d=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist',str(VOLUME)]))
    if d.get('DiskUUID','').upper()!='44850DE5-5A93-43B2-AAC9-C455AF6047E4' or d.get('BusProtocol')!='USB' or d.get('Internal') is not False:
        raise RuntimeError('Target is not the designated external UMaster USB EFI partition.')
    return {k:d[k] for k in ('DeviceIdentifier','DiskUUID','BusProtocol','MountPoint','Internal') if k in d}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['check','install','rollback'],nargs='?',default='check')
    mode=parser.parse_args().mode
    release=json.loads((RELEASE/'release.json').read_text())
    expected=json.loads((RELEASE/'efi-before-manifest.json').read_text())
    disk=identity()
    require(manifest(RELEASE/'payload/EFI')==release['payload_manifest'],'Payload drift.')
    baseline=(RELEASE/'backup/config.plist').read_bytes()
    candidate=(RELEASE/'payload/EFI/OC/config.plist').read_bytes()
    require(sha(baseline)==release['baseline_config_sha256'],'Backup config drift.')
    require(sha(candidate)==release['candidate_config_sha256'],'Candidate config drift.')
    current=manifest(EFI)
    target=EFI/'OC/Kexts'/NAME
    installed=dict(expected)
    installed['OC/config.plist']=release['candidate_config_sha256']
    installed.update({'OC/Kexts/'+NAME+'/'+k:v for k,v in release['new_bundle_manifest'].items()})
    if mode=='check':
        print(json.dumps({'disk':disk,'matches_baseline':current==expected,'matches_installed_candidate':current==installed,'mode':'read-only'},indent=2))
        return
    if mode=='install':
        require(current==expected,'EFI drift since review; rebuild and review the candidate first.')
        require(not target.exists(),'Driver destination already exists.')
        subprocess.run([str(RELEASE/'tools/preflight')],check=True)
        temporary=target.with_name('.'+NAME+'.asusfan-tmp')
        require(not temporary.exists(),'Staging directory already exists.')
        try:
            shutil.copytree(RELEASE/'payload/EFI/OC/Kexts'/NAME,temporary)
            require(manifest(temporary)==release['new_bundle_manifest'],'Staging content mismatch.')
            os.replace(temporary,target)
            atomic(EFI/'OC/config.plist',candidate)
        except Exception:
            # Restore only our known candidate bytes; do not clobber unrelated edits.
            if (EFI/'OC/config.plist').read_bytes()==candidate:atomic(EFI/'OC/config.plist',baseline)
            if target.exists() and manifest(target)==release['new_bundle_manifest']:shutil.rmtree(target)
            if temporary.exists() and manifest(temporary)==release['new_bundle_manifest']:shutil.rmtree(temporary)
            raise
        after=manifest(EFI)
        require(after==installed,'Post-write mismatch; inspect before any reboot.')
        receipt={'status':'EFI-installed-runtime-not-yet-validated','disk':disk,'before':current,'after':after,
                 'config_sha256':sha(candidate),'new_bundle':NAME,'reboot_performed':False}
        (BASE/'installation.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print('Installed exactly the reviewed config change and new driver. Running drivers have not changed.')
    else:
        require(current==installed,'EFI differs from our installed candidate; refusing to overwrite/delete unknown changes.')
        require(manifest(target)==release['new_bundle_manifest'],'Installed bundle drift.')
        atomic(EFI/'OC/config.plist',baseline)
        shutil.rmtree(target)
        require(manifest(EFI)==expected,'Rollback file manifest mismatch.')
        (BASE/'rollback.json').write_text(json.dumps({'status':'EFI-baseline-restored','disk':disk,'reboot_performed':False},indent=2)+'\n')
        print('Restored the exact baseline EFI files. A loaded driver remains until a later normal reboot.')

if __name__=='__main__':main()
