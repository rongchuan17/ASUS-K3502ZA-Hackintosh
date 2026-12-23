#!/usr/bin/env python3
"""Install the status-only S1 build; config.plist and power settings stay unchanged."""
from pathlib import Path
import hashlib,json,os,shutil
root=Path(__file__).resolve().parent;oc=Path('/Volumes/OC/EFI/OC');binary=Path('Contents/MacOS/NootedGreen')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(oc/'config.plist')==json.loads((root/'config-identity.json').read_text())['normal_sha256']
assert sha(oc/'Kexts/NootedGreen.kext'/binary)=='0b8db3db1850426aa20bef5e65562d7447df9a47e79c6817ddc6b4cffc58fc5d'
build=json.loads((root/'build-identity.json').read_text())
assert sha(root/'NootedGreen.kext'/binary)==build['sha256']
# Verify the full EFI backup made before any mutation.
backup=root/'baseline-20261027/EFI-working-v10'
manifest=json.loads((root/'baseline-20261027/efi-manifest.json').read_text())
for name,digest in manifest.items():assert sha(backup/name)==digest,name
for p in oc.parent.rglob('*'):
 if p.is_file():assert sha(p)==manifest[str(p.relative_to(oc.parent))],str(p)
stage=oc/'Kexts/NootedGreen-sleepdiag-staged.kext';old=oc/'Kexts/NootedGreen-v10-sleep-baseline.kext'
assert not stage.exists() and not old.exists()
shutil.copytree(root/'NootedGreen.kext',stage,copy_function=shutil.copy2)
assert sha(stage/binary)==build['sha256']
(oc/'Kexts/NootedGreen.kext').rename(old)
try:stage.rename(oc/'Kexts/NootedGreen.kext')
except BaseException:
 old.rename(oc/'Kexts/NootedGreen.kext');raise
os.sync()
assert sha(oc/'config.plist')==json.loads((root/'config-identity.json').read_text())['normal_sha256']
(root/'installation-status.json').write_text(json.dumps(dict(installed_uuid=build['uuid'],previous_uuid='3784A38D-4E76-360E-AC99-5FDD9D8CA040',config_changed=False,pmset_changed=False,control_activated=False,rebooted=False),indent=2)+'\n')
print('Installed S1 status-only build:',build['uuid'])
print('v10 preserved; config and pmset unchanged. Save work and restart manually before testing.')
