import switch as s
from pathlib import Path
import tempfile,shutil
s.local()
with tempfile.TemporaryDirectory(dir='.') as tmp:
 oc=Path(tmp)/'OC';oc.mkdir()
 for k in (s.baseline,s.rcs,s.K):shutil.copytree(k,oc/'Kexts'/k.name)
 for f,b in [('config.plist',s.new),('config.before-rcs1-20261216.plist',s.base),('config.before-bcs5-20261216.plist',s.old)]:s.write(oc/f,b)
 s.apply(oc)
 s.validate(oc,s.want)
 s.cfg(oc,s.want,s.new);s.validate(oc,s.new)
 check=s.validate
 def fail(oc,c):
  if c==s.want:raise ValueError('readback')
  check(oc,c)
 s.validate=fail
 try:s.apply(oc)
 except ValueError as x:assert str(x)=='readback'
 else:raise AssertionError()
 check(oc,s.new)
 print('PASS: switch, restore and readback failure rollback')
