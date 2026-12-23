from incident import *
from epochs import parse
from collections import Counter
base=json.load(open('begin.json'))
p=Path('live')
rows,gaps=merge(sorted(p.glob('*.bin')))
print('unique',len(rows),'gaps',len(gaps),'largest',max(gaps,default=None))
if not rows:raise SystemExit('no wake data')
n,start,end,*rest=list(parse((p/'end.epoch').read_bytes()))[-1]
print('epoch',n,start,end,'coverage ms',[(r[2]-end)/1e6 for r in (rows[0],rows[-1])])
print('events',Counter((r[1],r[3]) for r in rows if r[3]==0))
for label in ('early','late'):
 d=json.load(open(p/(label+'.json')))
 assert d['session']==base['session']
 print(label,d['time'],d['issues'],d['observations'])
 faults=[(d['phase']['snapshot_ns']//1000-age,e,k) for age,e,k,epoch in d['rare']['faultAgeModuloUs'] if epoch==n]
 print('faults',faults)
 for k,v in d['counters'].items():
  if k.startswith(('csb-','bcs5-')) or 'timeout' in k or 'over50' in k or 'reset' in k:
   if base['counters'].get(k)!=v:print(k,base['counters'].get(k),v)
 for k in ['push','display']:
  r=d['q7'][k]['rows']
  print(k,len(r),'first ms',[(round((t-end/1000)/1000,3),kind,c) for i,t,kind,c in r if t>end/1000][:6])
 print('long Q3',[(round((t-end/1000)/1000,3),e,age,c) for t,age,c,e,ok,ch in d['phase']['events'] if end/1000<t<end/1000+500000 and age>=8000][:20])
report(rows,[u for u,e,k in faults if e=='rcs' and k=='idleTimeout'])
