from identity import *
import tempfile,shutil
with tempfile.TemporaryDirectory() as tmp:
 r=Path(tmp)/'isolated';oc=r/'EFI/OC';back=Path(tmp)/'copies'
 def clone(src,dst):
  for fp in src.rglob('*'):
   target=dst/fp.relative_to(src)
   if fp.is_dir():target.mkdir(parents=True,exist_ok=True)
   else:
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(fp.read_bytes())
    target.chmod(fp.stat().st_mode&0o777)
 clone(prev,r)
 clone(dv.BASELINE_V24/'EFI/OC/Kexts',oc/'Kexts')
 name=snap['active_kext'];src,=(root/'07-增量诊断').glob('20261213-v9au-*/kernel-v9au/candidate-build/'+name)
 clone(src,oc/'Kexts'/name)
 def check(base,config):
  assert sha(oc/'config.plist')==sha(config/'EFI/OC/config.plist')
  assert all(sha(r/i['target_rel'])==sha(base/i['target_rel']) for i in dv.COMPONENTS)
  sp.run(['codesign','--verify','--strict','--deep',r/bundle],check=True)
  print('checked actual 6 hashes, config, deep signature',base.name,'OK',flush=True)
 check(prev,prev)
 def verify_current():
  assert sha(oc/'config.plist')==rec['after_config_sha256']
  assert dv.cmd_verify_post_reboot(r,oc)['status']=='PASS'
  sp.run(['codesign','--verify','--deep','--strict',r/bundle],check=True)
  assert sha(r/p)==sha('/'/p)
 def apply():
  res=dv.cmd_apply(r,oc,back)
  print('apply',res['status'],sha(oc/'config.plist'),flush=True)
  verify_current()
 from unittest.mock import patch
 apply()
 current=oc/'Kexts'/dv.KEXT_CANDIDATE_NAME
 def last():
  return Path(read(back/'latest-prev.json')['snapshot'])
 before=last()
 print('previous originally',read(before/'backup-manifest.json')['active_kext'])
 def io_error(source,destination,*args,**kwargs):
  assert Path(destination)==current and r in current.parents
  print('temporary destination exists at copy start?',current.exists())
  raise OSError('simulated failed copy in temporary fixture only')
 with patch.object(dv.shutil,'copytree',side_effect=io_error):
  try:dv.cmd_apply(r,oc,back)
  except Exception as err:print('retry',type(err).__name__,str(err)[:270])
 result=dv.cmd_verify_post_reboot(r,oc)
 print('after retry',result['status'],result['detail']['active_kext'],'installed in copy',current.exists(),'old_snapshot_intact',before.exists(),'pointer_changed',before!=last())
 print('latest target',read(last()/'backup-manifest.json')['active_kext'],'snapshot has target kext',(last()/'EFI/OC/Kexts'/dv.KEXT_CANDIDATE_NAME).exists())
 print('config_hash_ok',sha(oc/'config.plist')==rec['after_config_sha256'],'libs_ok',result['all_userland_ok'])
 try:print('rollback',dv.cmd_rollback_prev(r,oc,back)['status'])
 except Exception as err:print('rollback error',str(err)[:188])
