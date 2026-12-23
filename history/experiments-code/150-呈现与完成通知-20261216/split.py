from align import *
for i,e in enumerate(('rcs','ccs')):
 records={}
 for p in paths:
  rows=parse(p)
  last=None
  for r in rows:
   if r[1]!=5071 or r[3]!=i:continue
   if last and last[5]==1 and r[5]==24 and (last[4]+1)%6==r[4] and r[0] in raw:
    records[r[0]]=(last[2]//1000,r[2]//1000)
   last=r
 pairs=sorted((b,a) for a,b in records.values());keys=[b for b,a in pairs]
 result=[]
 for t,age,c,eng,_,changed in sorted(events):
  if eng!=e or changed:continue
  if age==16383:
   if (t,e) not in extended:continue
   age=extended[t,e]
  cand=[(a,b) for b,a in pairs[bisect_left(keys,t-250):bisect_right(keys,t)]]
  if len(cand)!=1:continue
  a,b=cand[0]
  result.append((age,a-(t-age),b-a,t-b))
 for l,h in [(2000,8333),(8333,16383),(16383,4194303)]:
  s=[r for r in result if l<=r[0]<h]
  print(e,l,'age,submit to 1,1 to 24,24 to callback',*[stats(list(v)) for v in zip(*s)],'within100',sum(r[2]<=100 for r in s),'invalid',sum(min(r)<0 for r in s))
