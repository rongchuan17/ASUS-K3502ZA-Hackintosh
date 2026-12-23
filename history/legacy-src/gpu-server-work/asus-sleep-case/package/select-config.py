#!/usr/bin/env python3
"""Explicitly select one inspected boot configuration; never edits pmset or kexts."""
import datetime,hashlib,json,os,pathlib,sys,plistlib
root=pathlib.Path(__file__).resolve().parent;oc=pathlib.Path('/Volumes/OC/EFI/OC');cfg=oc/'config.plist'
if len(sys.argv)!=2 or sys.argv[1] not in ['normal','control']:sys.exit('Usage: python3 select-config.py normal|control')
ids=json.loads((root/'config-identity.json').read_text());current=cfg.read_bytes();digest=hashlib.sha256(current).hexdigest()
if digest not in [ids['normal_sha256'],ids['control_sha256']]:sys.exit('Config changed since inspection; stop and inspect before replacing.')
source=root/('config-normal-v10.plist' if sys.argv[1]=='normal' else 'config-control-no-gpu.plist')
data=source.read_bytes();expected=ids['normal_sha256'] if sys.argv[1]=='normal' else ids['control_sha256']
assert hashlib.sha256(data).hexdigest()==expected;plistlib.loads(data)
if data==current:sys.exit('Already selected; no changes.')
backup=root/'config-switch-backups';backup.mkdir(exist_ok=True)
(backup/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.plist')).write_bytes(current)
temp=oc/'config-sleep-test-staged.plist';assert not temp.exists()
temp.write_bytes(data);assert hashlib.sha256(temp.read_bytes()).hexdigest()==expected
os.replace(temp,cfg);os.sync()
print('Selected',sys.argv[1],'; restart manually after saving work. Only inspected GPU matching / plugin enablement differs. No pmset changes.')
