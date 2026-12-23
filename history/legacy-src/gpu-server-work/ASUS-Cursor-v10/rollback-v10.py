#!/usr/bin/env python3
import hashlib,json,os,pathlib,datetime
root=pathlib.Path(__file__).resolve().parent
r=json.loads((root/'installation-status.json').read_text());oc=pathlib.Path(r['boot_oc'])
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
old=oc/'Kexts/NootedGreen-v9-preserved.kext';active=oc/'Kexts/NootedGreen.kext';binary=pathlib.Path('Contents/MacOS/NootedGreen')
assert sha(old/binary)==r['previous_binary_sha256']
assert sha(active/binary)==r['new_binary_sha256']
assert sha(oc/'config.plist')==r['new_config_sha256'],'Config changed since v10 installation; inspect before rollback'
backup=pathlib.Path(r['backup'])/'OC/config.plist'
assert sha(backup)==r['previous_config_sha256']
temp=oc/'config-v10-rollback.plist';assert not temp.exists()
temp.write_bytes(backup.read_bytes());os.replace(temp,oc/'config.plist')
removed=oc/'Kexts'/('NootedGreen-v10-removed-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.kext')
active.rename(removed)
try:old.rename(active)
except BaseException:
 removed.rename(active);raise
os.sync();print('Restored v9 and original config. Restart manually.')
