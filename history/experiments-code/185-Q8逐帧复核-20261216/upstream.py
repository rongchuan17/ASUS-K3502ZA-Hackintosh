from ambient import *
def summary(files):
 g=sample(files);buckets=collections.defaultdict(list)
 for f in files:
  d=json.load(open(f))
  q=d['q8'];p=d['q7']['push']['rows'];k=d['q6']['rows']
  for x,r in list(g.items()):
   if min(x-q[0][1],x-p[0][1],x-k[0][1])<1000 or min(q[-1][1],p[-1][1],k[-1][1])<x+r[1]:continue
   t=x+r[1]-r[3]
   picks=[m for _,m,tier,bit,reason,*_ in k if abs(m-t)<=100 and tier==0 and bit==1 and reason=='attempt']
   if len(picks)!=1:continue
   m=picks[0]; prior=max(j for _,j,*_ in p if j<=m)
   before=max(j for _,j,*_ in q if j<=m)
   buckets[r[0]].append((r[4],t-x,t-m,m-prior,m-before,r[3]))
   del g[x]
 for late,h in buckets.items():
  print(late,len(h),[st.median(a) for a in zip(*h)],'push near',sum(r[3]<100 for r in h),'completion near',sum(r[4]<100 for r in h))
if __name__=='__main__':summary(sys.argv[1:])
