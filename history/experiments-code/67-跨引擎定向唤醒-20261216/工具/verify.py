from pathlib import Path
from statistics import median
import subprocess as sp
base=next(Path('..').glob('44-*/候选/metal-v430/libv9mtlinitfix.dylib'))
new=Path('候选/libv9mtlinitfix.dylib')
sp.run(['codesign','--verify','--strict',new],check=True)
for args in [['nm','-gUj'],['otool','-L']]:
 def read(p):return sorted(sp.check_output(args+[p],text=True).splitlines()[int(args[0]=='otool'):])
 assert read(base)==read(new)
 print(args[0],len(read(new)))
for v in [0,1]:
 for mode in ['opt','san']:
  a=Path('证据/test%d/%s.log'%(v,mode)).read_text().splitlines()
  assert a[-1]=='PASS'
  if v:assert a.pop(0)=='coexist PASS'
  r=[list(map(int,i.split())) for i in a[:-1]]
  assert len(r)==34 and all(t[:3]==[8,0,0] for t in r[:30])
  if v:assert all(t[3]==8 for t in r if t[0]==8)
  print(v,mode,'checks / 30',sum(t[3] for t in r[:30]),'median checks',median(t[3] for t in r[:30]),'median us',median(t[4] for t in r[:30])/1000,'40 checks',r[31][3])
