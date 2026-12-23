from ambient import *
def cohort(files):
 g=sample(files)
 data=[]
 for f in files:
  d=json.load(open(f))
  q=d['q8'];p=d['q7']['push']['rows'];k=d['q6']['rows']
  assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
  known={t:age for t,age,cost,e,done,ch in d['phase']['events'] if e=='rcs' and done and not ch and age<16383}
  spans=[(v-(age if age is not None else known.get(v,0)),v) for _,v,age,cb,ch in q if not ch]
  for x,r in list(g.items()):
   if min(x-q[0][1],x-p[0][1],x-k[0][1])<1000 or min(q[-1][1],p[-1][1],k[-1][1])<x+r[1]:continue
   t=x+r[1]-r[3]
   picks=[m for _,m,tier,bit,reason,*_ in k if abs(m-t)<=100 and tier==0 and bit==1 and reason=='attempt']
   if len(picks)!=1:continue
   m=picks[0]; prior=max(j for _,j,*_ in p if j<=m)
   before=max(j for _,j,*_ in q if j<=m)
   if m-prior>100:continue
   if not any(v==x+r[1] for a,v in spans):continue
   run=0;cursor=x
   for a,v in sorted((a,v) for a,v in spans if v>x and v<=m):
    run+=max(0,v-max(a,cursor));cursor=max(cursor,v)
   data.append((r[0],r[4],t-x,run,max(0,m-x-run),min(m-before,m-x),m-prior,r[3],r[2]))
   del g[x]
 return data
def report(rows):
 for late in (False,True):
  a=[r for r in rows if r[0]==late]
  if not a:continue
  print(late,len(a),[round(st.median(v),1) for v in list(zip(*a))[1:]],'last gap >=2ms',sum(r[5]>=2000 for r in a),'busy > half',sum(r[3]*2>r[2] for r in a))
if __name__=='__main__':report(cohort(sys.argv[1:]))
