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
 name=snap['active_kext'];src,=(root/'07-增量诊断').glob('20261213-v9at-*/kernel-v9at/candidate-build/'+name)
 clone(src,oc/'Kexts'/name)
 def check(base,config):
  assert sha(oc/'config.plist')==sha(config/'EFI/OC/config.plist')
  assert all(sha(r/i['target_rel'])==sha(base/i['target_rel']) for i in dv.COMPONENTS)
  sp.run(['codesign','--verify','--strict','--deep',r/bundle],check=True)
  print('checked actual 6 hashes, config, deep signature',base.name,'OK',flush=True)
 check(prev,prev)
 for fault in ['step:2','step:6','kext','plist',None,None]:
  try:res=dv.cmd_apply(r,oc,back,fault)
  except RuntimeError as er:
   print('apply',fault,er,flush=True)
   if not fault or 'Injected fault' not in str(er):raise
   check(prev,prev);continue
  assert not fault
  print('apply',res['status'],sha(oc/'config.plist'))
  assert sha(oc/'config.plist')==rec['after_config_sha256']
  assert dv.cmd_verify_post_reboot(r,oc)['status']=='PASS'
  if not globals().get('rolled'):
   print('prev',dv.cmd_rollback_prev(r,oc,back)['status'])
   check(prev,prev);rolled=True
  else:
   try:dv.cmd_rollback_v24(r,oc,dv.BASELINE_V24)
   except RuntimeError as err:print('DEFAULT failure',err)
   assert dv.cmd_verify_post_reboot(r,oc)['status']=='PASS'
   print('explicit',dv.cmd_rollback_v24(r,oc,old))
   check(old,dv.BASELINE_V24)
   print('full MTL main file matches baseline',sha(r/p)==sha(old/p),'__text',text(r/p)==text(old/p))
