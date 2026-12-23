from pathlib import Path
import statistics as st,struct,json,collections
for p in sorted(Path('.').glob('?C-dual.bin')):
 n=p.name[:2]
 tr=json.load(open(n+'-after.json'))['trace']
 d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 lo=min(x[0] for x in d);hi=max(x[8] for x in d)
 q=collections.defaultdict(list)
 for l in open(n+'.ws'):
  if l.startswith('Q '):
   _,o,k,t,g=l.split()
   q[k].append((int(t),int(g)))
 v=max(q.values(),key=lambda v:len(set(t for t,g in v)))
 for a,b in [(lo-500000000,lo),(lo,hi),(hi,hi+500000000)]:
  assert v[0][0]<a<b<v[-1][0]
  vals=[(t,g) for t,g in v if a<=t<b]
  ev=[(x*1000,y*1000) for x,y,k,z in tr['intervals_us'] if not z and k=='rcs' and x*1000<b and y*1000>a]
  print(n,'ms',round((b-a)/1e6),'submissions',len(set(t for t,g in vals)),'WS cumulative fraction',round((vals[-1][1]-vals[0][1])/(b-a),3),'RCS long fraction',round(sum(min(y,b)-max(x,a) for x,y in ev)/(b-a),3))
