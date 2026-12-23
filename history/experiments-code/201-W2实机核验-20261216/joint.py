from coupled import extract
from pathlib import Path
from statistics import median
import json,collections
def matches(d):
 if d.get('issues') or not d.get('q7') or d['rare']['faultCount']:return
 j=extract(d)
 for a,b,cb in j['ccs']:
  if b-a<6000:continue
  overlap=[(x,y,k) for x,y,k in j['rcs'] if a<y and x<b]
  for x,y,k in overlap:
   if not a<=x<b:continue
   q=d['q7']['display']['rows'];p=d['q7']['push']['rows']
   if not q or not p:continue
   visible=q[0][1]<x and q[-1][1]>y
   times=[t for _,t,e,_ in q if e==6]
   gap=max([v-u for u,v in zip(times,times[1:]) if u<y and x<v],default=0) if visible else 0
   queued=sum(x<t<min(b,y) for _,t,*_ in p) if p[0][1]<x and p[-1][1]>min(b,y) else -1
   blocks=[(e,v-u,v-end) for u,v,e,sat in d['trace']['intervals_us'] for end in [b if e=='ccs' else y] if not sat and e in ('rcs','ccs') and abs(v-end)<100]
   yield (d['session'],x,b),(b-a,x-a,y-x,y-b,gap,queued,blocks)
if __name__=='__main__':
 r={}
 for base in sorted(Path('..').glob('[12]??-*')):
  if not 154<=int(base.name[:3])<=201:continue
  for f in sorted(base.glob('*.json')):
   if f.stat().st_size<100000:continue
   d=json.loads(f.read_bytes())
   if not isinstance(d,dict):continue
   for key,v in matches(d):
    if key not in r or v[4]>r[key][1][4]:r[key]=(str(base.name[:3])+'/'+f.name,v)
 for key,(f,v) in sorted(r.items()):
  if v[0]>=16000:print(f,key[1],v)
 print('total',len(r),'sessions',collections.Counter(k[0][:6] for k in r))
