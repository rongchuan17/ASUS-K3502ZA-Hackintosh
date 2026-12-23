import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import switch as s
def release(oc):
 for i in range(10):
  try:s.umount(oc);return
  except s.sp.CalledProcessError:
   if i==9:raise
   time.sleep(3)
s.local()
mp=s.info().get('MountPoint')
if mp:
 p=Path(mp)
 s.need(p.parent==Path('/private/tmp') and p.name.startswith('q1.') and p.is_mount(),'unexpected mount')
 oc=p/'EFI/OC'
 try:s.validate(oc,s.want)
 finally:release(oc)
oc=s.mount(True)
try:
 s.validate(oc,s.want)
 s.log('read only remount verified',oc)
finally:release(oc)
s.need(not s.info().get('MountPoint'),'still mounted')
s.local()
s.log('Q1 verified. CTX2 backup retained. Manual restart pending.')
