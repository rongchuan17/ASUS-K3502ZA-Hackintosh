import json
from pathlib import Path
def data():
 for p in sorted(Path('..').glob('1[5-9][0-9]-*')):
  if int(p.name[:3])<154 or int(p.name[:3])>196:continue
  for f in sorted(p.glob('*.json')):
   if f.stat().st_size<100000:continue
   d=json.loads(f.read_text())
   if not isinstance(d,dict) or not d.get('q7') or d.get('issues') or d['rare']['faultCount'] or not d.get('q6'):continue
   c=[t for t,u,k,e,ok,ch in d['phase']['events'] if e=='ccs' and ok and not ch and u>=2000]
   if not c:continue
   q=d['q6']['rows'];a=d['q7']['display']['rows']
   if not q or not a:continue
   l=max(a[0][1],q[0][1]);h=min(a[-1][1],q[-1][1])
   yield f,d,c,sum(l<t<h for t in c)
if __name__=='__main__':
 for f,d,c,n in data():print(f.parent.name[:3],f.name,d['session'][:5],len(c),n)
