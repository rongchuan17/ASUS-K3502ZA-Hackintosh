"""Simulate version transitions only in a new TemporaryDirectory."""
from offline import *
from unittest.mock import patch
def j(p):return json.loads(p.read_text())
def trial():
 with tempfile.TemporaryDirectory(prefix='v9ax-audit-') as tmp:
  root,oc,b=test.make_sandbox_from_v24(Path(tmp)); assert all(str(p).startswith(tmp+'/') for p in (root,oc,b))
  log=b/'tx-journal.json'; good=b/'last-known-good.json'
  def state():
   k,h,libs=test.observe_state(root,oc)
   sha=d.sha256_file(oc/'Kexts'/k/'Contents/MacOS/NootedGreen')
   return k, 'actual='+sha[:10], [libs[c['name']][:8] for c in d.COMPONENTS]
  d.cmd_apply(root,oc,b)
  print('candidate',state(),d.KEXT_V9AW_SHA256[:10],d.KEXT_V9AV_SHA256[:10],d.has_full_mtl_bundle(root))
  p=oc/'Kexts'/d.KEXT_CANDIDATE_NAME;p.rename(Path(tmp)/'saved')
  shutil.copytree(d.V9AV_KEXT_PATH,p,symlinks=True)
  print('prior',state(),j(good)['active_kext'])
  res=d.cmd_apply(root,oc,b)
  print('repair',res['kext_install_mode'],state(),'promoted',j(good)['known_good'],j(good)['known_good_reason'],j(good)['active_kext_sha256'][:10])
  prev=d.cmd_rollback_prev(root,oc,b)
  print('rollback-prev',prev['pointer'],state())
  d.cmd_apply(root,oc,b)
  try:d.cmd_rollback_v24(root,oc,d.BASELINE_V24,backup_dir=b,inject_fault='userland_write_fail_2nd+recover_fail')
  except RuntimeError as err:print('pending',j(log)['state'],state())
  old=j(log)
  assert old['state']=='RECOVERY_PENDING'
  d.cmd_rollback_v9aw(root,oc,backup_dir=b)
  print('rollback while pending',j(log)['state'],'tx_changed',j(log)['tx_id']!=old['tx_id'],'snapshot_exists',Path(old['pre_snapshot']).exists(),d.cmd_resume_tx(root,oc,b)['status'])
  class SimExit(BaseException):pass
  original=d.atomic_install_file
  def interrupted(*a,**kw):
   original(*a,**kw)
   raise SimExit()
  with patch.object(d,'atomic_install_file',interrupted):
   try:d.cmd_rollback_v24(root,oc,d.BASELINE_V24,backup_dir=b)
   except SimExit:pass
  old=j(log);print('interrupted',old['state'],state())
  assert old['state']=='IN_PROGRESS'
  print('apply after interrupt',d.cmd_apply(root,oc,b)['status'],j(log)['state'],'tx_changed',j(log)['tx_id']!=old['tx_id'],d.cmd_resume_tx(root,oc,b)['status'],state())
trial()
