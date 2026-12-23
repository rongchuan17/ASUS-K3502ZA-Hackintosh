"""Restore only this candidate's original config. Does not unload modules or perform power actions."""
from pathlib import Path
import argparse
import hashlib
import json
import os
from host_common import digest,files,verify_volume

ROOT=Path(__file__).resolve().parent;VOLUME=Path('/Volumes/OC')
def main():
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');a=p.parse_args()
    m=json.loads((ROOT/'candidate-manifest.json').read_text());b=json.loads((ROOT/'checks/baseline.json').read_text())
    verify_volume(m['partition_uuid']);cfg=VOLUME/'EFI/OC/config.plist';sha=digest(cfg)
    if sha not in (m['candidate_config_sha256'],m['baseline_config_sha256']):raise ValueError('unknown config; preserve and stop')
    expected=dict(b['efi_manifest']);expected['OC/config.plist']=sha;expected.update(m['new_kext_files'])
    if files(VOLUME/'EFI')!=expected:raise ValueError('other EFI content drifted')
    original=(ROOT/'backup/EFI/OC/config.plist').read_bytes()
    if hashlib.sha256(original).hexdigest()!=m['baseline_config_sha256']:raise ValueError('rollback file corrupt')
    if a.apply and sha!=m['baseline_config_sha256']:
        temp=cfg.parent/('.ASUS-SJ3-'+m['case_uuid']+'.restore')
        with temp.open('xb') as f:f.write(original);f.flush();os.fsync(f.fileno())
        os.replace(temp,cfg)
        expected['OC/config.plist']=m['baseline_config_sha256']
        if files(VOLUME/'EFI')!=expected:raise ValueError('restore verification failed')
    print(json.dumps({'applied':a.apply,'baseline_config_on_disk':digest(cfg)==m['baseline_config_sha256'],'running_module_not_unloaded':True,'power_actions':[]}))
if __name__=='__main__':main()
