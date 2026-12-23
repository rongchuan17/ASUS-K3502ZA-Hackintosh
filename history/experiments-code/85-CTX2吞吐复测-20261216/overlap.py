from pathlib import Path
import struct,statistics
for root in (next(Path('..').glob('81-*')),Path('.')):
 for f in sorted(root.glob('[4567]C-dual.bin')):
  data=list(struct.iter_unpack('<9Q',f.read_bytes()[20:]))
  assert len(data)==1600
  events=[]
  for a,b,c,d,gs,ge,cs,ce,done in data:
   assert a<=gs<=ge<=cs<=ce<=done
   for k,start,end in [(0,a,done),(1,gs,ge),(2,cs,ce)]:
    events.extend([(start,k,1),(end,k,-1)])
  active=[0]*3
  prev=min(events)[0]
  hist=[0]*9
  both=union=0
  for t,k,inc in sorted(events):
   if t>prev:
    hist[active[0]]+=t-prev
    if any(active[1:]):union+=t-prev
    if all(active[1:]):both+=t-prev
   active[k]+=inc
   prev=t
  assert active==[0]*3
  print(root,f.stem,'avg outstanding, %>=4, reported GPU overlap ms, %union',round(sum(i*v for i,v in enumerate(hist))/sum(hist),2),round(100*sum(hist[4:])/sum(hist),2),round(both/1e6,3),round(100*both/union,2))
