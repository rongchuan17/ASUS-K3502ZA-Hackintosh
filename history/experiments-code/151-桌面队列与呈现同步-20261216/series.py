import sys,json,glob,collections,statistics as st
from pathlib import Path
from bisect import bisect_left,bisect_right
def sample(path):
 p=Path(path)
 name=p.stem
 d=json.load(open(p.with_name(name+'-after.json')))
 assert not d['issues']
 frames=p.with_suffix('.panel' if p.with_suffix('.panel').exists() else '.txt')
 v=[list(map(float,l.split())) for l in frames.read_text().splitlines()]
 assert v and all(r[6]==4 for r in v)
 q=collections.defaultdict(list)
 for l in p.read_text().splitlines():
  if l.startswith('CLIENT '):assert 'WindowServer' in l
  if l.startswith('R '):
   a,b,k,t,g=map(int,l.split()[1:])
   if t:q[k].append((a/1000,b/1000,t/1000,g/1000))
 obs=max(q.values(),key=lambda v:len(set(r[2] for r in v)))
 ts=sorted(set(r[2] for r in obs))
 ext={(t,e):age for t,e,age,c in d.get('rare',{}).get('matches',[])}
 spans=sorted((t-ext.get((t,e),age),t,c) for t,age,c,e,ok,new in d['phase']['events'] if ok and e=='rcs' and not new and (age<16383 or (t,e) in ext))
 return v,obs,ts,spans,d
def sources():
 return sorted(glob.glob('../109-*/*C.ws')+glob.glob('../111-*/*C.ws')+glob.glob('../113-*/*C.ws'))+sys.argv[1:]
if __name__=='__main__':
 for p in sources():
  v,obs,ts,spans,d=sample(p)
  z=[];hits=[0]*3
  for t in ts[1:]:
   if not spans[0][0]+5000<t<spans[-1][0]-5000:continue
   for i,shift in enumerate([-4000,0,4000]):
    delta=min((a-t-shift for a,b,c in spans),key=abs)
    if abs(delta)<=250:
     hits[i]+=1
     if not shift:z.append(delta)
  print(Path(p).stem,len(ts),len(spans),hits, [round(x,1) for x in st.quantiles(z,n=10)] if z else [])
