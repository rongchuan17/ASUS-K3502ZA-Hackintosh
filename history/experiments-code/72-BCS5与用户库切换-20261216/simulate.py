import switch as s
from pathlib import Path
import shutil,tempfile
with tempfile.TemporaryDirectory(dir='.') as t:
 p=Path(t).resolve()
 oc=p/'OC';oc.mkdir()
 for k in (s.baseline,s.rcs):shutil.copytree(k,oc/'Kexts'/k.name)
 s.write(oc/'config.plist',s.old)
 s.write(oc/'config.before-rcs1-20261216.plist',s.base)
 s.install(oc)
 s.cfg(oc,s.old,s.new);s.check(oc,s.new,True)
 s.cfg(oc,s.new,s.old);s.check(oc,s.old,True)
 s.L=p/s.L.name;s.M=p/s.M.name
 shutil.copytree(s.W/'回退'/s.L.name,s.L)
 shutil.copyfile(s.W/'回退'/s.M.name,s.M);s.M.chmod(0o755)
 s.B=p/'stage';s.X=s.B/s.L.name;s.Y=s.B/s.M.name
 s.os.chown=lambda *args:None
 s.stage()
 for x,y in ((s.xn,s.mn),(s.xo,s.mo)):
  s.swap(s.L,s.X);s.swap(s.M,s.Y);s.libs(s.L,s.M,x,y)
 print('PASS')
