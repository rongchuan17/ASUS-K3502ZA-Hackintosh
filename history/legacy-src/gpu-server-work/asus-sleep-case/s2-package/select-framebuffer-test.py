#!/usr/bin/env python3
"""Select one reviewed framebuffer-power comparison; no reboot or pmset change."""
import datetime,hashlib,json,os,pathlib,plistlib,sys
r=pathlib.Path(__file__).resolve().parent;o=pathlib.Path('/Volumes/OC/EFI/OC');cfg=o/'config.plist';sha=lambda b:hashlib.sha256(b).hexdigest()
if len(sys.argv)!=2 or sys.argv[1] not in ['normal','native']:sys.exit('Usage: select-framebuffer-test.py normal|native')
ids=json.loads((r/'config-identity.json').read_text());current=cfg.read_bytes()
assert sha(current) in [ids['normal_sha256'],ids['control_sha256'],ids['native_framebuffer_sha256']],'Config changed: inspect before replacing'
a=plistlib.loads((r/'config-normal-v10.plist').read_bytes());b=plistlib.loads((r/'config-native-framebuffer.plist').read_bytes());g='7C436110-AB2A-4BBB-A880-FE41995C9F82'
args=a['NVRAM']['Add'][g]['boot-args'];assert b['NVRAM']['Add'][g]['boot-args'].split()==args.split()+['-ngreenfbdpms'];b['NVRAM']['Add'][g]['boot-args']=args;assert a==b,'More than one variable changed'
name='config-normal-v10.plist' if sys.argv[1]=='normal' else 'config-native-framebuffer.plist';data=(r/name).read_bytes();expected=ids['normal_sha256'] if sys.argv[1]=='normal' else ids['native_framebuffer_sha256'];assert sha(data)==expected
if current==data:sys.exit('Already selected; no changes')
backup=r/'config-switch-backups';backup.mkdir(exist_ok=True);(backup/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.plist')).write_bytes(current)
staged=o/'config-framebuffer-test-staged.plist';assert not staged.exists();staged.write_bytes(data);assert sha(staged.read_bytes())==expected;os.replace(staged,cfg);os.sync();assert sha(cfg.read_bytes())==expected
print('Selected',sys.argv[1],': only -ngreenfbdpms differs from normal. Restart manually. No pmset or kext changes.')
