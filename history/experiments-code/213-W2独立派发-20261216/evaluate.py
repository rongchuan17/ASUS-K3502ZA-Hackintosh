from activity import *
import itertools
orders=[[0,1,2],[2,1,0],[1,2,0],[0,2,1],[2,0,1],[1,0,2]]
assert sorted(tuple(r) for r in orders)==list(itertools.permutations(range(3)))
prefix=sys.argv[1] if len(sys.argv)>1 else 'trial/d'
meta=collections.defaultdict(dict);queues=collections.defaultdict(dict);cb={}
for line in open(prefix+'.err'):
 v=line.split()
 if not v:continue
 if v[0]=='queue':
  i,k,t,a=map(int,v[1:]);assert k not in queues[i];queues[i][k]=(t,a)
 if v[0] in ('renderLaunch','second'):
  i,t=map(int,v[1:]);meta[i][v[0]]=t
 if v[0]=='cb':
  i,k,x,y=map(int,v[1:]);assert x<=y and (i,k) not in cb;cb[i,k]=(x,y)
ref=json.load(open('boot.json'))
def guard(key):
 d=json.load(open(prefix+str(key)+'.json'))
 assert not d['issues'] and not d['w2'] and not d['rare']['faultCount'] and d['session']==ref['session']
 for k,v in ref['counters'].items():
  if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k:assert d['counters'][k]==v
 return d
prev=guard('-before')
rows=collections.defaultdict(dict)
csbs=[];active=collections.Counter()
for idx,l in enumerate(open(prefix+'.txt')):
 i,m,enc,start,ret,rend,end,w,cs,ce,rs,re=map(int,l.split())
 assert i==idx-1 and m==(orders[i//3][i%3] if i>=0 else 0)
 assert cb[i,0]==(cs,ce) and cb[i,4]==(rs,re)
 assert enc<=start<=meta[i]['renderLaunch']<=meta[i]['second']<=ret<=rend<=end and end-start<=50000000
 assert start<=cs<=ce<=end and start<=rs<=re<=rend
 if not Path(prefix+str(i)+'.json').exists():print('pending guard',i);continue
 d=guard(i)
 delta=d['counters']['perf-rb-submits-ccs']-prev['counters']['perf-rb-submits-ccs'];prev=d
 data=Path(prefix+str(i)+'.bin').read_bytes();assert len(data)==163872*3
 h,j,k=[struct.unpack_from('<I',data,n*163872+12)[0] for n in range(3)]
 assert 0<j-h<4096
 p=Path(prefix+str(i)+'.slice');p.write_bytes(data[163872:327744])
 r=records(p);assert min(r)<=h and max(r)==j and r[h][2]<=start
 ev=events(p)
 def pick(e):
  return [(c,round(x-start/1000),round(y-start/1000)) for x,y,c in jobs(ev[e]) if start/1000<=x<y<=end/1000]
 c=pick(1);rr=pick(0)
 for tag,a in enumerate((rr,c)):
  active.update((tag,h) for h in {v[0] for v in a})
 q=[(k,round((t-start)/1000),round((a-queues[i-1].get(k,(0,0))[1])/1000)) for k,(t,a) in queues[i].items() if start<=t<=end]
 metrics=[round((t-enc)/1000) for t in [start,ret,rend,end]]+[w]
 print('batch',i,m,metrics,'CCS delta',delta,c,'RCS',rr,'queue id submit gpu',q,'metal',[(round((x-start)/1000),round((y-start)/1000)) for x,y in [(cs,ce),(rs,re)]])
 csbs.append((i,m,c,rr,q))
 if i>=0:rows[i//3][m]=metrics
print('contexts',active)
complete=[r for r in rows.values() if len(r)==3]
print('complete',len(complete),'cb',len(cb))
if complete:
 for m in range(3):print('mode',m,'medians',*[median(a) for a in zip(*(r[m] for r in complete))])
 for u,v in [(1,0),(2,0),(2,1)]:
  for k in [2,3]:
   delta=[r[u][k]-r[v][k] for r in complete]
   print(u,'minus',v,k,'paired',delta,'median',median(delta),'faster',sum(z<0 for z in delta))
if Path(prefix+'-after.json').exists():
 print('post guard',guard('-after')['time'])
 print('max timed',max(int(l.split()[1]) for l in open(prefix+'.log') if l.split()[0] in ('compile','start','render','post')))
 print('full',len(complete)==6 and len(cb)==38 and 'exit 0' in Path(prefix+'.log').read_text())
