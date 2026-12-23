from align import *
seen={}
for path in paths:
 rows=parse(path)
 for engine in range(3):
  last=None
  for r in rows:
   if r[1]!=5071 or r[3]!=engine:continue
   if last and last[5]==1 and r[5]==24 and (last[4]+1)%6==r[4] and r[0] in raw and r[2]>last[2] and r[0]-last[0]<len(rows):
    assert seen.setdefault(r[0],(engine,last[2]//1000,r[2]//1000))==(engine,last[2]//1000,r[2]//1000)
   last=r
for engine in range(3):
 other=[i for i in range(3) if i!=engine]
 for lo,hi in [(3000,8333),(8333,10000000)]:
  pairs=[(a,b) for e,a,b in seen.values() if e==engine and lo<=b-a<hi]
  if not pairs:continue
  print('engine',engine,lo,stats([b-a for a,b in pairs]))
  for i in other:
   ts=sorted(r[2]//1000 for r in raw.values() if r[3]==i)
   mid=[len(between(ts,a+500,b-500)) for a,b in pairs]
   print('other',i,'middle',sum(x>0 for x in mid),stats(mid),'near',*[sum(bool(between(ts,b+offset-100,b+offset+100)) for a,b in pairs) for offset in (-1000,0,1000)])
