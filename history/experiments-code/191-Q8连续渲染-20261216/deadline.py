from pairs import *
def deadlines(path):
 d=json.loads(path.read_text())
 events=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'])
 depth={};level=0
 for t,k in events:
  level+=(k==2)-(k==6)
  if k==6: depth[t]=level
 low=min(depth.values())
 work=list(jobs(path))
 panel=path.with_name(path.stem.split('-')[0]+'.panel')
 valid=None
 if panel.exists():
  times=[float(l.split()[5])*1e6 for l in panel.read_text().splitlines()[23:120]]
  nearest=[min(depth,key=lambda t:abs(v-t)) for v in times]
  assert all(abs(t-v)<100 for t,v in zip(nearest,times))
  valid=set(zip(nearest,nearest[1:]))
 for x,y in zip(depth,list(depth)[1:]):
  if valid is not None and (x,y) not in valid:continue
  if depth[x]!=low or not 7500<=y-x<=18000:continue
  s=next((t for t,k in events if x<t<y and k==2),None)
  check=next((t for t,k in events if x<t<y and k==5),None)
  if not s or not check or s-x>=8333:continue
  a=[r for r in work if -800<=r[0]-s<=300]
  if len(a)!=1:continue
  start,end,long,short=a[0]
  if not short or end>=check:continue
  yield x,y-x,start-x,long,end-short-start-long,short,end-x,check-x
def report(paths):
 rows={r[0]:r for p in paths for r in deadlines(p)}
 late=[v for v in rows.values() if v[1]>12500]
 print('qualified',len(rows),'late',len(late))
 if not late:return
 print('advance start by 0.25/0.5/1/2ms, second completion back inside budget',*[sum(v[6]-delta<8333<=v[6] for v in late) for delta in (250,500,1000,2000)])
 print('median start,first,gap,second,end,check',*[st.median(c) for c in list(zip(*late))[2:]])
 print('first late',sum(v[2]+v[3]>=8333 for v in late),'second crosses',sum(v[2]+v[3]<8333<=v[6] for v in late),'gap alone',sum(v[6]-v[4]<8333<=v[6] for v in late))
for p in ['188-*','190-*']:
 print(p)
 report(next(Path('..').glob(p)).glob('*-after.json' if p=='188-*' else '*-before.json'))
