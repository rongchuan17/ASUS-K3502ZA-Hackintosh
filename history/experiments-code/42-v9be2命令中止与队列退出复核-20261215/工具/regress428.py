from run import *
from refine import new
h.versions['428']=new
def regression():
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  d=Path(tmp)
  old=(prev/'工具/lifecycle.m').read_text()
  (d/'late.m').write_text((prev/'工具/late.m').read_text().replace('#include "lifecycle.m"',old))
  for name,path in [('lifecycle',prev/'工具/lifecycle.m'),('late',d/'late.m'),('group',next(root.glob('33-v9be2多队列*/工具/group.m'))),('notify',next(root.glob('33-v9be2多队列*/工具/notify.m'))),('fixture',next(root.glob('31-v9be2并发*/工具/fixture.m')))]:
   for flag in (False,True):
    exe=h.compile_case(d,'428',path,checked=flag,measure=name=='lifecycle')
    out=h.run(exe)
    tag='428-'+name+('-checked' if flag else '-fast')
    (a/(tag+'.log')).write_text(out)
    print(tag,out[-198:],flush=True)
if __name__=='__main__':regression()
