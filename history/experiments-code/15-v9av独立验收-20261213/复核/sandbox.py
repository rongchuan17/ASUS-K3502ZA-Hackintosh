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
 for fault in ['step:2','step:6','kext','plist']:
  try:dv.cmd_apply(r,oc,back,fault)
  except RuntimeError as er:
   assert 'Injected fault' in str(er),er
   check(prev,prev);print('apply fault restored',fault,flush=True)
  else:raise AssertionError(fault)
 apply()
 for action,fn in [('prev',lambda tag:dv.cmd_rollback_prev(r,oc,back,tag)),('v24',lambda tag:dv.cmd_rollback_v24(r,oc,dv.BASELINE_V24,back,tag))]:
  for tag in ['step:1','step:2','step:6','plist']:
   try:fn(tag)
   except RuntimeError as er:
    assert 'Injected fault' in str(er),er
    verify_current()
    print('rollback fault restored',action,tag,flush=True)
   else:raise AssertionError(tag)
  print(fn(None)['status'])
  if action=='prev':
   check(prev,prev);assert sha(r/p)==sha(prev/p);apply()
  else:
   check(old,dv.BASELINE_V24)
   print('main matches baseline',sha(r/p)==sha(old/p),'text',text(r/p)==text(old/p))
