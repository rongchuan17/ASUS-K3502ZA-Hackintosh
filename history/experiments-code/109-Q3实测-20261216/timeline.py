from pathlib import Path
import json,struct,statistics as st,collections
def describe(name,data):
 if data:print(name,len(data),'min median p95 max',*[round(x,2) for x in (min(data),st.median(data),sorted(data)[int(.95*len(data))],max(data))])
def stats(a,b,lo,hi):
 q=b['trace'];p=b['phase']
 assert all(a[k]['snapshot_ns']/1000<lo<hi<b[k]['snapshot_ns']/1000 for k in ['trace','phase'])
 for k in ['trace','phase']:
  d=b[k]['count']-a[k]['count']
  z=[t for t in b[k]['intervals_us' if k=='trace' else 'events'] if t[int(k=='trace')]>a[k]['snapshot_ns']/1000]
  print(k,'expected',d,'observed',len(z))
  assert d==len(z)
 print('A2I,changed',*[list(y-x for x,y in zip(a['phase'][k],p[k])) for k in ['calls','changed']])
 for e in ['rcs','ccs','bcs']:
  events=[(t,age,cb) for t,age,cb,k,ok,new in p['events'] if k==e and ok and not new and age<16383 and cb<4095]
  starts=[(x,y) for x,y,k,sat in q['intervals_us'] if k==e and not sat and lo<=y<=hi]
  pairs=[]
  for x,y in starts:
   match=[(t,age,cb) for t,age,cb in events if abs(t-y)<=200]
   if len(match)==1:
    t,age,cb=match[0]
    pairs.append((age,cb,y-t-cb,x-(t-age),y-x))
  print(e,'Q2 waits',len(starts),'matches',len(pairs))
  for k,col in zip(('submitToCSB','callback','afterReturn','blockedAfterSubmit','wait'),zip(*pairs)):describe(k,col)
if __name__=="__main__":
 for path in sorted(Path('.').glob('?C-dual.bin')):
  n=path.name[:2];print(n)
  a,b=[json.load(open(n+'-'+k+'.json')) for k in ['before','after']]
  assert a['session']==b['session'] and not a['issues']+b['issues']
  d=list(struct.iter_unpack('<13Q',path.read_bytes()[20:]));assert len(d)==1600
  lo=min(x[0] for x in d)/1000;hi=max(x[8] for x in d)/1000
  stats(a,b,lo,hi)
  stats(a,b,max(a[k]['snapshot_ns'] for k in ['phase','trace'])/1000+1,min(b[k]['snapshot_ns'] for k in ['phase','trace'])/1000-1)
