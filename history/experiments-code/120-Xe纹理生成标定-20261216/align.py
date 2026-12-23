import json,statistics as st,sys
for p in sys.argv[1:]:
 d=json.load(open(p+'.json'));q=d['trace']['intervals_us'];v=d['phase']['events']
 print(p)
 for k in ('ccs','bcs','rcs'):
  items=[]
  for a,b,e,s in q:
   if s or e!=k:continue
   m=[(y,t,c) for y,t,c,en,o,n in v if en==e and abs(y-b)<=200 and o and not n]
   if len(m)!=1:continue
   y,t,c=m[0]
   other='ccs' if k=='rcs' else 'rcs'
   z=min((r for r in v if r[3]==other and r[4] and not r[5]),key=lambda r:abs(r[0]-y),default=None)
   items.append((b-a,c,z[0]-y if z else 1e9,y-b))
  for long in (False,True):
   a=[r for r in items if (r[0]>8333)==long]
   if not a:continue
   print(k,long,len(a),'max cb',max(r[1] for r in a),'near',*[sum(abs(r[2])<=us for r in a) for us in (50,200,1000)],'offset',int(st.median([r[2] for r in a])))
