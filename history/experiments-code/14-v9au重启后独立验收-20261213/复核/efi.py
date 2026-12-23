from identity import *
u=dv.EFI_UUID
assert u.upper()=='9C84351A-3C37-40DE-897C-8AA97861A58B'
def disk():return plistlib.loads(sp.check_output(['diskutil','info','-plist',u]))
d=disk();print(d.get('DeviceIdentifier'),d.get('VolumeUUID'),d.get('DiskUUID'),d.get('MountPoint'),flush=True)
assert d.get('Internal') and u in (d.get('VolumeUUID'),d.get('DiskUUID'))
mnt=Path(sys.argv[1])/'efi'
mounted=False
if not d.get('MountPoint'):
 mnt.mkdir(exist_ok=True)
 assert not list(mnt.iterdir())
 sp.run(['sudo','-n','diskutil','mount','readOnly','-mountPoint',mnt,u],check=True)
 mounted=True
else:mnt=Path(d['MountPoint'])
try:
 d=disk();assert d['MountPoint']==str(mnt)
 print('EFI',mnt,'writable',d.get('WritableVolume'))
 oc=mnt/'EFI/OC'
 h=sha(oc/'config.plist')
 print('actual config',h)
 assert rec['after_config_sha256']==h
 print('EFI check',dv.validate_oc_config(oc,(oc/'config.plist').read_bytes(),dv.KEXT_CANDIDATE_NAME,rec['binary_sha256']))
 v=dv.cmd_verify_post_reboot(Path('/'),oc); print('post-reboot',v['status'])
 assert v['status']=='PASS'
 for name in [snap['active_kext'],dv.KEXT_V24_NAME,dv.KEXT_CANDIDATE_NAME]:
  print(name,sha(oc/'Kexts'/name/'Contents/MacOS/NootedGreen'))
finally:
 if mounted and disk().get('MountPoint')==str(mnt):sp.run(['sudo','-n','diskutil','unmount',mnt],check=True)
