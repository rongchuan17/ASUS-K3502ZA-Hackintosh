from timeline import *
def get(n):
 rows=extract(n);out=[]
 for r in rows:
  sub=[u for u in r[2] if u>=0];checks=[u for u in r[5] if u>=0]
  comp=[u for u in r[6] if u>=0]
  if not checks or not comp or not sub:continue
  # Previous submit after preceding completion, before current completion.
  last=[u for u in r[6] if u<0]
  if len(last)<2:continue
  count=sum(last[-2]<u<last[-1] for u in r[2])
  out.append((r['long'],sub[0],checks[0],comp[0],count,checks[0]-sub[0]))
 return out
for n in sys.argv[1:]:
 data=get(n)
 for flag in (False,True):
  s=[r for r in data if r[0]==flag]
  print(n,flag,len(s),'prev 0/1/2',collections.Counter(r[4] for r in s),'check before next submit',sum(r[5]<0 for r in s),'post-submit',summary([r[5] for r in s if r[5]>=0]),'sub<6ms check>8.33',sum(r[1]<6000 and r[2]>=8333 for r in s))
