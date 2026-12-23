from evaluate import *
queue=defaultdict(dict)
for l in open(out/'metal'):
 v=l.split()
 if v[0]=='queue':
  i,k,t,ns=map(int,v[1:]);assert k not in queue[i];queue[i][k]=(t,ns)
metrics=defaultdict(dict)
for line in open(out/'times'):
 i,n,enc,start,ret,rend,end,wait,cs,ce,rs,re=map(int,line.split())
 if not (out/f'b{i}.json').exists():continue
 assert len(queue[i])==2
 if i>=0:assert set(queue[i])==set(queue[i-1])
 q,ev=load(i)
 fetch=[]
 for k,(metal,finish) in enumerate([(rs,re),(cs,ce)]):
  ids=[id for id,(stamp,ns) in queue[i].items() if ns-queue[i-1].get(id,(0,0))[1]==finish-metal]
  assert len(ids)==1
  stamp=queue[i][ids[0]][0]
  assert start<=stamp<=end
  pushes=[p for p in q if p.engine==k and p.kind==4 and start<=p.begin<=p.end<=end]
  s=[(a,p) for a in q for p in pushes if a.engine==k and a.kind==3 and a.begin<=p.begin and p.end<=a.end and p.seq<a.seq and (a.ch,p.arg) in chosen[k]]
  if len(s)!=1:break
  a,p=s[0]
  j=[(x*1e3,y*1e3) for x,y,ctx in activity.jobs(ev[k]) if ctx==p.arg and p.begin-1000<=x*1e3<y*1e3<=end]
  if len(j)!=1:break
  x,y=j[0]
  fetch.append((a.begin,p.begin,x,y,stamp,metal,ids[0]))
 if len(fetch)!=2:print('no unique queue',i);continue
 r,c=fetch
 vals=[(v-start)/1e3 for v in (c[0],r[0])]+[(r[0]-c[0])/1e3,(r[3]-c[3])/1e3,(r[3]-r[0])/1e3,(c[3]-c[0])/1e3,(max(c[3],r[3])-min(c[0],r[0]))/1e3]+[(a[4]-a[0])/1e3 for a in (r,c)]+[(a[5]-a[2])/1e3 for a in (r,c)]
 print('detail',i,n,r[-1],c[-1],*[round(t) for t in vals])
 if i>=0:metrics[i//2][n]=vals
for lim in (None,250):
 work=[(k,v) for k,v in metrics.items() if set(v)=={1,4} and (lim is None or (min(v[1][2],v[4][2])>0 and abs(v[1][2]-v[4][2])<=lim))]
 print('offset diff limit',lim,'pairs',[k for k,v in work])
 for col in (2,3,4,5,6):
  if work:print('col',col,'1 4 paired us',*[round(median(v[m][col] for k,v in work)) for m in [1,4]],round(median(v[4][col]-v[1][col] for k,v in work)))
