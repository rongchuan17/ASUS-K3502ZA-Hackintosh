from activity import *
import itertools
prefix='trial/d'
orders=[[0,1,2],[2,1,0],[1,2,0],[0,2,1],[2,0,1],[1,0,2]]
assert sorted(tuple(r) for r in orders)==list(itertools.permutations(range(3)))
table=collections.defaultdict(dict);cb={};commit={}
for l in open(prefix+'.err'):
 v=l.split()
 if v[0]=='cb':
  i,k,a,b=map(int,v[1:]);assert (i,k) not in cb and a<=b
  cb[i,k]=a,b
 if v[0]=='renderLaunch':
  i,x=map(int,v[1:]);assert i not in commit;commit[i]=x
for idx,l in enumerate(open(prefix+'.txt')):
 i,m,enc,start,ret,rend,end,w,cs,ce,rs,re=map(int,l.split());n=4 if m==2 else 1
 assert i==idx-1 and m==(orders[i//3][i%3] if i>=0 else 0)
 assert enc<=start<=commit[i]<=ret<=rend<=end and end-start<=50000000
 assert cb[i,4]==(rs,re) and commit[i]<=rs<=re<=rend
 assert all(start<=cb[i,k][0]<=cb[i,k][1]<=end for k in range(n))
 assert cs==cb[i,0][0] and ce==cb[i,n-1][1]
 if m==0:assert ce<=commit[i]
 if not Path(prefix+str(i)+'.json').exists():print('missing guard',i);continue
 d=json.load(open(prefix+str(i)+'.json'));assert not d['issues'] and not d['w2'] and d['counters']['bcs5-count']==1
 ev=events('slices/'+str(i)+'.bin')
 def select(j):
  return [(c,round(x-start/1000),round(y-start/1000)) for x,y,c in jobs(ev[j]) if start/1000<=x<y<=end/1000]
 cc=select(1);rr=select(0)
 hit=[(c,a,b) for c,a,b in rr if abs(a-(re-start)/1000)<100]
 metrics=[round((t-enc)/1000) for t in [start,commit[i],rend,end]]+[w]
 if i>=0:table[i//3][m]=metrics
 print(i,m,metrics,'CCS',cc,'RCS',rr,'near reported end',hit)
complete=[r for r in table.values() if len(r)==3]
print('complete',len(complete),'cb',len(cb))
if complete:
 for m in range(3):print('mode',m,'medians',*[median(a) for a in zip(*(r[m] for r in complete))])
 for u,v in [(1,0),(2,0),(2,1)]:
  for k in [2,3]:
   delta=[r[u][k]-r[v][k] for r in complete]
   print(u,'minus',v,k,'paired',delta,'median',median(delta),'faster',sum(z<0 for z in delta))
