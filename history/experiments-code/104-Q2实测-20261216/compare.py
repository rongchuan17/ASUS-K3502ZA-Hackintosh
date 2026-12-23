import struct,json,statistics as st,re,collections,ast
from pathlib import Path
base=json.load(open('boot.json'))
tot=collections.defaultdict(collections.Counter)
temps=[max(ast.literal_eval(l[6:])) for p in ['run.log','paired.log'] for l in Path(p).read_text().splitlines() if l.startswith('temps ')]
for p in sorted(Path('.').glob('?C-dual.bin')):
 n=p.name[:2]
 if not Path(n+'-after.json').exists() or not Path(n+'-after.json').stat().st_size:continue
 a,b=[json.load(open(n+'-'+k+'.json')) for k in ['before','after']]
 assert a['session']==b['session']==base['session'] and not (a['issues']+b['issues']+a['observations']+b['observations'])
 l=p.with_suffix('.log').read_text()
 v,=re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',l)
 assert v==('v4.35' if n in ('6C','7C') else 'v4.34')
 assert 'checked=3200 errors=0 wrong=0' in l and 'TIMING invalid=0 compute_start_before_render_end=0' in l and 'tmo=0 active=0 pending=0' in l
 raw=p.read_bytes();assert struct.unpack_from('<5I',raw)==(0x31444352,2,104,8,200)
 d=list(struct.iter_unpack('<13Q',raw[20:]));assert len(d)==1600
 lo=min(x[0] for x in d);hi=max(x[8] for x in d)
 start=int(re.search('STAGE 401 (.+)',l)[1])
 display=[list(map(float,l.split())) for l in open(n+'.txt')]
 assert all(x[6]==4 for x in display)
 ts=list(dict.fromkeys(x[5] for x in display if lo<=x[5]*1e9<=hi))
 gaps=[(y-x)*1000 for x,y in zip(ts,ts[1:])]
 assert min(gaps)>0
 interval=b['trace']['count']-a['trace']['count']
 events=[(x*1000,y*1000,k) for x,y,k,sat in b['trace']['intervals_us'] if a['trace']['snapshot_ns']<y*1000<=b['trace']['snapshot_ns']]
 print(n,v,'peak',temps[int(n[0])-5],'trace',len(events),interval)
 assert len(events)==interval and a['trace']['snapshot_ns']<lo<hi<b['trace']['snapshot_ns']
 def diff(k):return b['counters'][k]-a['counters'][k]
 assert diff('slot1-notram')==b['trace']['invalid_page']-a['trace']['invalid_page']
 spans=sorted((x[g],x[g+1]) for x in d for g in [4,6])
 end=0;hits=collections.Counter()
 for s,e in spans:
  if end and s-end>5e6:
   hits['long']+=1
   for k in ['rcs','ccs','bcs']:
    ev=[(x,y) for x,y,j in events if j==k and x<s and y>end]
    if ev:
     hits[k]+=1
     if min(abs(y-s) for x,y in ev)<100000:hits[k+'100']+=1
  end=max(end,e)
 c=collections.Counter(pairs=1600,ns=hi-start,frames=len(gaps),late=sum(x>12.5 for x in gaps),bad=diff('slot1-notram'),calls=diff('ctx1-slot-calls'),peer=diff('q1-peerqueued'),scan=diff('q1-peerscan'))
 c.update(hits);tot[v].update(c)
 print(round(1600e9/(hi-start)),max(gaps),c)
for v,c in tot.items():print(v,round(c['pairs']*1e9/c['ns']),round(c['late']/c['frames'],3),c)
