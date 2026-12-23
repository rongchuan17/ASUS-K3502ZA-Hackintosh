from natural_stats import *
for eng in ['rcs','ccs','bcs']:
 for low,hi in [(3000,8333),(8333,1e9)]:
  spans=[];hits=[];startdiff=[];other=[];near=[]
  for d in ds[1:]:
   q=d['trace']['intervals_us'];p=d['phase']['events']
   for a,b,e,sat in q:
    if e!=eng or sat or not low<=b-a<hi or a<max(q[0][1],p[0][0])+50000 or b>p[-1][0]-500:continue
    spans.append(b-a)
    other.append(any(f!=e and f in ('rcs','ccs') and min(y,b)-max(x,a)>=1000 for x,y,f,_ in q))
    cand=[r for r in p if r[3]==e and r[4] and -10<=b-r[0]-r[2]<=250]
    if len(cand)==1:
     t,age,c,*_=cand[0];hits.append(b-t-c)
     if age<16383:startdiff.append(a-(t-age))
    near.append(any(f!=e and f in ('rcs','ccs') and abs(t-b)<=250 for t,_,_,f,_,_ in p))
  print(eng,low,len(spans),sum(other),sum(near),len(hits),stats(hits),len(startdiff),stats(startdiff))
