import switch as s
from pathlib import Path
import tempfile,shutil
s.local()
with tempfile.TemporaryDirectory(dir='.') as tmp:
 oc=Path(tmp)/'OC';oc.mkdir()
 for k in (s.baseline,s.rcs,s.K,s.prev,s.ctx2,s.q1,s.slot1,s.slot2,s.slot3,s.q2,s.q3,s.q4,s.q5,s.gt1,s.q6,s.q7,s.w1,s.q8,s.w2):shutil.copytree(k,oc/'Kexts'/k.name)
 for f,b in [('config.plist',s.was),(s.q8back,s.q8config),(s.w1back,s.w1config),(s.q7back,s.q7config),(s.q6back,s.q6config),(s.gt1back,s.gt1config),(s.q5back,s.q5config),(s.q4back,s.q4config),(s.q3back,s.q3config),(s.q2back,s.q2config),(s.q1back,s.q1config),(s.slot1back,s.slot1config),(s.slot2back,s.slot2config),(s.slot3back,s.slot3config),(s.oldback,s.new),(s.ctx2back,s.ctx2config),(s.ctx1back,s.ctx1config),('config.before-rcs1-20261216.plist',s.base),('config.before-bcs5-20261216.plist',s.old)]:s.write(oc/f,b)
 s.apply(oc)
 s.validate(oc,s.want)
 s.cfg(oc,s.want,s.was);s.validate(oc,s.was)
 check=s.validate
 def fail(oc,c):
  if c==s.want:raise ValueError('readback')
  check(oc,c)
 s.validate=fail
 try:s.apply(oc)
 except ValueError as x:assert str(x)=='readback'
 else:raise AssertionError()
 check(oc,s.was)
 print('PASS: switch, restore and readback failure rollback')
