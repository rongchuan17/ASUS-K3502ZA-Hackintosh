from pathlib import Path
import struct,statistics,math,re
def stats(x):
 return tuple(round(v/1e6,4) for v in [sum(x)/8,statistics.median(x),sorted(x)[math.ceil(.99*len(x))-1],max(x)])
for p in sorted(Path('.').glob('?C-dual.bin')):
 l=p.with_suffix('.log').read_text()
 assert 'errors=0 wrong=0' in l and 'tmo=0 active=0 pending=0' in l
 raw=p.read_bytes()
 assert struct.unpack_from('<5I',raw)==(0x31444352,2,104,8,200)
 data=list(struct.iter_unpack('<13Q',raw[20:]))
 assert len(data)==1600
 t=int(re.search('STAGE 401 (.+)',l)[1])
 print(p.stem,'rate',round(1600e9/(max(x[8] for x in data)-t)))
 for name,idx in [('render',(0,1,9,10,4,5)),('compute',(2,3,11,12,6,7))]:
  rows=[]
  for x in data:
   a,b,c,d,e,f=[x[k] for k in idx]
   assert a<=b<=x[8] and a<=c<=d<=x[8] and a<=e<=f<=x[8]
   rows.append([b-a,c-b,d-c,e-d,f-e])
  print(name,'sum/8,median,p99,max ms')
  for k,seq in zip(['commit','toKernel','kernel','toGPU','GPU'],zip(*rows)):
   print(k,*stats(seq),'negative',sum(y<0 for y in seq))
