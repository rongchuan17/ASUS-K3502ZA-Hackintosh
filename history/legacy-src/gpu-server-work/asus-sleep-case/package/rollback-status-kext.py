#!/usr/bin/env python3
from pathlib import Path
import hashlib,json,os,datetime
root=Path(__file__).resolve().parent;oc=Path('/Volumes/OC/EFI/OC');binary=Path('Contents/MacOS/NootedGreen')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ids=json.loads((root/'config-identity.json').read_text());build=json.loads((root/'build-identity.json').read_text())
cfg=oc/'config.plist';assert sha(cfg) in [ids['normal_sha256'],ids['control_sha256']],'Config changed; inspect before rollback'
old=oc/'Kexts/NootedGreen-v10-sleep-baseline.kext';active=oc/'Kexts/NootedGreen.kext'
assert sha(old/binary)=='0b8db3db1850426aa20bef5e65562d7447df9a47e79c6817ddc6b4cffc58fc5d'
assert sha(active/binary)==build['sha256']
normal=(root/'config-normal-v10.plist').read_bytes();assert hashlib.sha256(normal).hexdigest()==ids['normal_sha256']
temp=oc/'config-sleep-rollback.plist';assert not temp.exists()
temp.write_bytes(normal);os.replace(temp,cfg)
saved=oc/'Kexts'/('NootedGreen-sleepdiag-removed-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.kext')
active.rename(saved)
try:old.rename(active)
except BaseException:
 saved.rename(active);raise
os.sync();print('Restored tested v10 and normal config. Restart manually. No pmset changes.')
