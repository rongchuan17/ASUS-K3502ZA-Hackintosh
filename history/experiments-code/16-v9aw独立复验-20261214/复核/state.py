from pathlib import Path
import sys,subprocess as sp,json,hashlib,plistlib,struct,tempfile
o=Path(__file__).resolve().parents[1];e=o/'证据'
c,=(o.parent/'07-增量诊断').glob('20261213-v9aw-*')
sys.path.insert(0,str(c/'deploy'))
import deploy_v9aw as d
m=json.loads((c/'manifest.json').read_text())
receipt=json.loads(next((c/'deploy').glob('apply-live-*.json')).read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check_efi(oc):
 x=oc/'config.plist'
 print('efi_config',sha(x),sha(x)==receipt['after_config_sha256'])
 print('efi_ng',d.validate_oc_config(oc,x.read_bytes(),m['kernel']['name'],m['kernel']['sha256'])[1:])
def read_efi():
 i=d.diskutil_info()
 print('EFI partition',i.get('DeviceIdentifier'),i.get('DiskUUID'),i.get('MountPoint'),flush=True)
 if i.get('MountPoint'):check_efi(Path(i['MountPoint'])/'EFI/OC');return
 with tempfile.TemporaryDirectory(prefix='v9aw-readonly-',dir='/private/tmp') as tmp:
  args=['/usr/sbin/diskutil','mount','readOnly','-mountPoint',tmp,d.EFI_UUID]
  for prefix in ([],['/usr/bin/sudo','-n']):
   if sp.run(prefix+args).returncode!=0:continue
   try:
    assert d.diskutil_info().get('MountPoint')==tmp
    check_efi(Path(tmp)/'EFI/OC')
   finally:sp.run(prefix+['/usr/sbin/diskutil','unmount',d.EFI_UUID],check=True)
   return
  print('EFI_UNVERIFIED')
snap=Path(receipt['snapshot_before'])
for k,v in m['userland'].items():
 dst=Path('/')/v['dst_rel']
 assert sha(dst)==sha(o.parent/v['src'])==v['sha256']==receipt['userland'][k]
 assert sha(snap/'files'/v['dst_rel'])==v['v9av_sha256']
 d.verify_codesign(dst)
 print(k,v['version'],sha(dst),'previous backup matches',flush=True)
for p in [Path('/')/d.MTL_BUNDLE_REL,snap/'files'/d.MTL_BUNDLE_REL,c/m['kernel']['path']]:
 d.verify_codesign(p,deep=True)
 print('strict deep signature',p.name,'OK')
assert sha(c/m['kernel']['path']/'Contents/MacOS/NootedGreen')==m['kernel']['sha256']
x=snap/'EFI/OC/config.plist'
assert sha(x)==receipt['before_config_sha256']
new=d.update_oc_plist_for_kext(x.read_bytes(),d.KEXT_CANDIDATE_NAME,'ASUS K3502ZA v9aw full-fix')
assert hashlib.sha256(new).hexdigest()==receipt['after_config_sha256']
print('config reconstruction ok',receipt['after_config_sha256'])
info=d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=m['kernel']['module_uuid'])
(e/('verify-'+sys.argv[1]+'.json')).write_text(json.dumps(info,indent=2))
print({k:v for k,v in info.items() if k.endswith('status')})
root=plistlib.loads(sp.check_output(['ioreg','-a','-l','-d','1']))
if isinstance(root,list): root=root[0]
w=root['asus-wake-epoch-v1'];print('epoch',len(w),struct.unpack_from('<10I',w))
if sys.argv[1]=='start':read_efi()
