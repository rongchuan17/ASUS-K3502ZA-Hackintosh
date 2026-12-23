"""Local copy only. Observe file sets at write boundaries and retry on isolated copies."""
from pathlib import Path
from unittest.mock import patch
import sys,shutil,json,tempfile,plistlib,os
f=Path(__file__).resolve().parent
c,=(f.parents[1]/'07-增量诊断').glob('20261213-v9aw-*')
sys.path.insert(0,str(c/'deploy'))
import deploy_v9aw as d
m=json.loads((c/'manifest.json').read_text())
receipt=json.loads(next((c/'deploy').glob('apply-live*.json')).read_text())
snap=Path(receipt['snapshot_before'])
vs=['sha256','v9av_sha256','v24_sha256']
def state(tag):
 cfg=oc/'config.plist'
 ng,=[v['BundlePath'] for v in plistlib.loads(cfg.read_bytes())['Kernel']['Add'] if v.get('Enabled') and v['BundlePath'].startswith('NootedGreen')]
 exists=(oc/'Kexts'/ng/'Contents/MacOS/NootedGreen').is_file()
 row=''.join('WAV'[vs.index(next(k for k in vs if v[k]==d.sha256_file(root/v['dst_rel'])))] for v in m['userland'].values())
 matches=[k for k in vs if all(d.sha256_file(root/v['dst_rel'])==v[k] for v in m['userland'].values())]
 print(tag,ng,'present',exists,'vector',row,'matches',matches,'cfg',d.sha256_file(cfg)[:12],flush=True)
 return ng,exists,matches
def verify(tag,version):
 z=state(tag)
 assert z[0]==[d.KEXT_CANDIDATE_NAME,d.KEXT_V9AV_NAME,d.KEXT_V24_NAME][version] and z[1] and vs[version] in z[2]
 d.verify_codesign(root/d.MTL_BUNDLE_REL,deep=True)
 d.validate_oc_config(oc,(oc/'config.plist').read_bytes(),z[0])
def fail_file(fn,tag):
 count=[]
 put=d.atomic_install_file
 def fail(src,dst,*args,**kw):
  assert root in dst.parents
  count.append(dst.name)
  if len(count)==2:raise OSError('isolated write failure')
  return put(src,dst,*args,**kw)
 try:
  with patch.object(d,'atomic_install_file',fail):fn()
 except Exception as err:
  print(tag,'error',str(err)[:160],count)
  assert 'isolated write failure' in str(err)
 else:raise AssertionError(count)
 state(tag+' after error')
with tempfile.TemporaryDirectory(prefix='v9aw-local-copy-') as tmp:
 root=Path(tmp)/'root';oc=root/'EFI/OC';bk=Path(tmp)/'backups'
 def clone(source,target):
  for item in source.rglob('*'):
   dest=target/item.relative_to(source)
   if item.is_dir():dest.mkdir(parents=True,exist_ok=True)
   else:
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(item.read_bytes());dest.chmod(item.stat().st_mode&0o777)
 clone(snap/'files',root)
 oc.mkdir(parents=True);shutil.copy(snap/'EFI/OC/config.plist',oc)
 for pkg in [d.V9AV_DIR/'kernel-v9av/candidate-build'/d.KEXT_V9AV_NAME,d.BASELINE_V24/'EFI/OC/Kexts'/d.KEXT_V24_NAME]:
  clone(pkg,oc/'Kexts'/pkg.name)
 verify('seed',1)
 def apply():return d.cmd_apply(root,oc,bk)
 def prev():return d.cmd_rollback_prev(root,oc,bk,prefer_distinct=True)
 def av():return d.cmd_rollback_v9av(root,oc)
 def baseline():return d.cmd_rollback_v24(root,oc,d.BASELINE_V24)
 print(apply()['status']);verify('first',0)
 assert d.sha256_file(oc/'config.plist')==receipt['after_config_sha256']
 print('identical',apply()['status'])
 ptr=(bk/'prev-distinct.json').read_bytes()
 old=d.os.replace
 def observe(src,dst):
  result=old(src,dst)
  if Path(src)==oc/'Kexts'/d.KEXT_CANDIDATE_NAME:state('between two renames')
  return result
 # Force a valid non-identical state as in the supplied same-name retry test.
 v=m['userland']['libv9hevcenc.dylib']
 shutil.copy(snap/'files'/v['dst_rel'],root/v['dst_rel'])
 with patch.object(d.os,'replace',observe):print('repair',apply()['status'])
 assert (bk/'prev-distinct.json').read_bytes()==ptr
 verify('repair result',0)
 print('default-pointer == distinct?',json.loads((bk/'latest-prev.json').read_text())['snapshot']==json.loads((bk/'prev-distinct.json').read_text())['snapshot'])
 d.cmd_rollback_prev(root,oc,bk);state('rollback-prev default')
 prev();verify('distinct',1)
 apply();fail_file(av,'rollback-v9av')
 av();verify('v9av retry',1)
 apply();fail_file(prev,'rollback-prev');prev();verify('prev retry',1)
 apply();fail_file(baseline,'rollback-v24');baseline();verify('v24 retry',2)
 x=plistlib.loads((oc/'config.plist').read_bytes());y=plistlib.loads(d.find_v24_config_plist(d.BASELINE_V24).read_bytes())
 for z in (x,y):
  for entry in z['Kernel']['Add']:
   if entry.get('BundlePath','').startswith('NootedGreen'):entry.pop('Comment',None)
 print('v24 plist matches except NG comments',x==y)
 print('v24 text matches original',d.extract_macho_text(root/d.MTL_BUNDLE_REL/d.MTL_EXEC_REL)==d.extract_macho_text(d.BASELINE_V24/'系统安装文件'/d.MTL_BUNDLE_REL/d.MTL_EXEC_REL))
