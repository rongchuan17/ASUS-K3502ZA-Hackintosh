from owners import *
from coupled import extract
import json
a,b=load(next(Path('..').glob('210-*')).as_posix()+'/a')
c,d=load('a')
j=extract(json.load(open('pre.json')))['ccs']
for k,z in d.items():
 if k not in b or c[k]!=a[k]:
  print('new',c[k],k,z[0][2:4]);continue
 t=z[0][2];dt=t-b[k][-1][2];gpu=z[0][3]-b[k][-1][3]
 if dt or gpu:print(c[k],k,'last,added GPU ms,nearest retained long CCS start us',round(t),round(gpu/1000,2),round(min((t-x for x,y,r in j),key=abs)))
print('gone',[a[k] for k in b if k not in d])
