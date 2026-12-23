from pathlib import Path
import sys,subprocess as sp,hashlib,json,tempfile,os,plistlib
o=Path(__file__).resolve().parents[1]; e=o/'证据'
a=next((o.parent/'07-增量诊断').glob('20261214-v9bb-审计*'))
sys.path.insert(0,str(a/'deploy'))
import deploy_v9bb as d
info=d.diskutil_info()
print('target',info['DeviceIdentifier'],info['Content'],info['DiskUUID'],'mounted',bool(info.get('MountPoint')),flush=True)
prev=info.get('MountPoint');mp=prev or tempfile.mkdtemp(prefix='v9bb-oc-check-',dir='/private/tmp')
mounted=False
try:
 if not prev:
  sp.run(["/usr/bin/sudo","-n","/usr/sbin/diskutil",'mount','readOnly','nobrowse','-mountPoint',mp,d.EFI_UUID],check=True)
  mounted=True
 if d.diskutil_info().get('MountPoint')!=mp:raise RuntimeError('mount mismatch')
 oc=Path(mp)/'EFI/OC'
 cfg=(oc/'config.plist').read_bytes()
 _,name,sha=d.validate_oc_config(oc,cfg,d.KEXT_CANDIDATE_NAME,d.KEXT_CANDIDATE_SHA256)
 rec=json.loads(next(a.glob('deploy/apply-live*json')).read_text())
 print('active',name,sha,'config_matches_deploy',hashlib.sha256(cfg).hexdigest()==rec['after_config_sha256'])
 print('kext plist match', (oc/'Kexts'/name/'Contents/Info.plist').read_bytes()==(a/'kernel-v9bb/candidate-build'/name/'Contents/Info.plist').read_bytes())
finally:
 if mounted:sp.run(["/usr/bin/sudo","-n","/usr/sbin/diskutil",'unmount',d.EFI_UUID],check=True)
 if not prev:os.rmdir(mp)
 print('mount restored',d.diskutil_info().get('MountPoint')==prev)
