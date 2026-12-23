import json,struct,statistics as st,collections,re,math
from pathlib import Path
tot=collections.defaultdict(collections.Counter)
rates=collections.defaultdict(list)
allrows=[]
for group in [104,106]:
 root=next(Path('..').glob(str(group)+'-*'))
 for p in sorted(root.glob('?C-dual.bin')):
  n=p.name[:2]
  log=p.with_suffix('.log').read_text()
  v,=re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',log)
  assert 'checked=3200 errors=0 wrong=0' in log and 'TIMING invalid=0 compute_start_before_render_end=0' in log
  a,b=[json.loads((root/(n+'-'+k+'.json')).read_text()) for k in ['before','after']]
  assert a['session']==b['session']=='753F23E8-A450-458A-A6F1-082A3C821656'
  assert not any(x[k] for x in [a,b] for k in ['issues','observations'])
  tr=b['trace'];ev=[(x*1000,y*1000,k) for x,y,k,z in tr['intervals_us'] if not z and y*1000>a['trace']['snapshot_ns']]
  assert len(ev)==tr['count']-a['trace']['count']
  d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  assert len(d)==1600
  lo=min(x[0] for x in d);hi=max(x[8] for x in d)
  span=hi-int(re.search('STAGE 401 (.+)',log)[1])
  times=[list(map(float,l.split())) for l in (root/(n+'.txt')).read_text().splitlines()]
  assert all(t[6]==4 for t in times)
  visible=list(dict.fromkeys(t[5]*1e9 for t in times if lo<=t[5]*1e9<=hi))
  gaps=[(y-x)/1e6 for x,y in zip(visible,visible[1:])]
  assert min(gaps)>0
  c=collections.Counter(pairs=len(d),ns=span,frames=len(gaps),late=sum(g>12.5 for g in gaps))
  for k in ['slot1-notram','ctx1-slot-calls','q1-peerqueued','q1-peerscan','ctx1-slot-flush-ns','csb-sem-fix-bcs','rcs-q-no-progress']:
   c[k]=b['counters'][k]-a['counters'][k]
  c['unmanaged']=tr['invalid_page']-a['trace']['invalid_page']
  q=collections.defaultdict(set)
  for l in (root/(n+'.ws')).read_text().splitlines():
   if l.startswith('Q '):
    _,_,k,t,g=l.split();q[k].add(int(t))
  ts=sorted(max(q.values(),key=len))
  end=0
  for s,e in sorted((x[i],x[i+1]) for x in d for i in [4,6]):
   if end and s-end>3e6:
    key='over5' if s-end>5e6 else '3to5'
    c[key]+=1
    if any(end<=t<s for t in ts):c[key+'WS']+=1
    for k in ['rcs','ccs','bcs']:
     if any(j==k and x<s and y>end and abs(y-s)<=100000 for x,y,j in ev):c[key+k]+=1
   end=max(end,e)
  commit=sorted((x[3]-x[2])/1e6 for x in d)
  rate=1600e9/span
  print(group,n,v,round(rate),c['late'],len(gaps),round(max(gaps),3),round(commit[1583],3))
  tot[v].update(c);rates[v].append(rate);allrows.append((v,c))
for v,c in tot.items():
 print(v,'rate',round(c['pairs']*1e9/c['ns']),'median',round(st.median(rates[v])),'late',round(c['late']/c['frames'],3),dict(c))
for i in range(0,len(allrows)-1,2):
 pair=dict(allrows[i:i+2]);x,y=pair['v4.34'],pair['v4.35']
 print('pair',1+i//2,'speed %',round(100*(x['ns']/y['ns']-1),2),'late pp',round(100*(y['late']/y['frames']-x['late']/x['frames']),2))
