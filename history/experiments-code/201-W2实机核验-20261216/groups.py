from joint import *
def group(d):
 q=d['q6']['rows'];display=d['q7']['display']['rows']
 for key,v in matches(d):
  x=key[1];y=x+v[2];phase='unknown'
  if q and q[0][1]+70<x<q[-1][1]-70:
   sel=[row for row in q if abs(row[1]-x)<=70]
   if len(sel)==1:phase='tier'+str(sel[0][2])
  if not display or not display[0][1]+800<x<y<display[-1][1]-800:continue
  near=any(-800<=x-t<=300 and k==2 for _,t,k,_ in display)
  yield key, (phase,near,v)
r={}
for p in sorted(Path('..').glob('[12]??-*')):
 if not 154<=int(p.name[:3])<=201:continue
 for f in sorted(p.glob('*.json')):
  if f.stat().st_size<100000:continue
  d=json.loads(f.read_bytes())
  if not isinstance(d,dict) or not d.get('q7') or not d.get('q6'):continue
  for key,item in group(d):
   if key not in r or r[key][0]=='unknown':r[key]=item
for near in (True,False):
 for level in ('tier0','tier2','unknown','any'):
  rows=[v for phase,match,v in r.values() if match==near and level in ('any',phase)]
  if not rows:continue
  print(near,level,len(rows),'sessions',collections.Counter(k[0][:6] for k,(ph,m,v) in r.items() if m==near and level in ('any',ph)),'median offset',median(v[3] for v in rows),'within100',sum(abs(v[3])<=100 for v in rows),'3-4ms',sum(3000<=v[3]<4000 for v in rows))
