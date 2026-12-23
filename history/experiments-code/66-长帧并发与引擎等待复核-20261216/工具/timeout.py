from pathlib import Path
import struct,re
tot=[0]*5
for p in sorted(Path('..').glob('56-*/证据/**/*eight.bin')):
 log=p.with_suffix('.log').read_text()
 m=re.search(r'MIXED queues=(\d+) samples=(\d+) checked=(\d+) errors=0 wrong=0 .* tmo=(\d+) active=0 pending=0',log)
 if not m:print('excluded',p.name);continue
 q,n,k,tmo=map(int,m.groups())
 rows=list(struct.iter_unpack('<6Q',p.read_bytes()))
 assert q==8 and len(rows)==n and k==n*2
 early=0
 for j,(a,b,c,d,e,f) in enumerate(rows):
  assert a<=b<=c<=d and a<=e<=f
  if d<f:
   early+=1
   print('before-render-end',p.parent.name,p.name,'queue',j//(n//q),'index',j%(n//q),'compute commit duration ms',(d-c)/1e6,'render start minus return ms',(e-d)/1e6,'render end minus return ms',(f-d)/1e6,'run tmo',tmo)
 if early!=tmo:print('different',p.parent.name,p.name,early,tmo,[(i,(d-c)/1e6,(c-f)/1e6) for i,(a,b,c,d,e,f) in enumerate(rows) if d-c>=250000000])
 tot=[a+b for a,b in zip(tot,[1,n,tmo,early,int(tmo>0)])]
print('runs pairs tmo early runs_with_tmo',*tot)
