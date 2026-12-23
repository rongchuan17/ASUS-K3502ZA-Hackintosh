from ambient import *
from intervals import extract
def report(files):
 data=collections.defaultdict(list)
 for f in files:
  d=json.load(open(f+'-after.json'))
  q=d['q8'];assert all(x[0]+1==y[0] for x,y in zip(q,q[1:]))
  p=d['q7']['push']['rows']
  known={t:age for t,age,cost,e,done,ch in d['phase']['events'] if e=='rcs' and done and not ch and age<16383}
  spans=[(v-(age if age is not None else known.get(v,0)),v) for _,v,age,cb,ch in q if not ch]
  pairs=list(extract(f));print(f,len(pairs))
  g=sample([f+'-after.json'])
  for x,(late,t,delay,age,s) in g.items():
   if x<max(q[0][1],p[0][1]) or x+t>min(q[-1][1],p[-1][1]):continue
   m=x+t-age
   hit=[r for r in pairs if abs(r[-1]-m)<500]
   if len(hit)!=1:continue
   gap,up,rem,delta,sep,still,aux,end=hit[0]
   push=max(k for _,k,*_ in p if k<=m)
   if m-push>100 or push<aux:continue
   first=aux+up
   busy=0;cursor=first
   for a,b in sorted((a,b) for a,b in spans if b>first and b<m):
    busy+=max(0,min(push,b)-max(a,cursor));cursor=max(cursor,b)
   data[late].append((s,aux-x,gap,up,push-first,busy,m-push,age,delay))
 for late,g in data.items():print(late,len(g),[round(st.median(c)) for c in zip(*g)],'long prep',sum(r[4]>=3000 for r in g))
if __name__=='__main__':report(sys.argv[1:])
