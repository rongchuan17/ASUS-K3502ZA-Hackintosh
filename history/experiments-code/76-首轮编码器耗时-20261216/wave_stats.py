from pathlib import Path
import struct,re,json
for p in sorted(Path('.').glob('[3456]B-dual.log')):
 n=p.name[:2];s=p.read_text()
 assert 'errors=0 wrong=0' in s and 'tmo=0 active=0 pending=0' in s and ('v4.34:waves' if n[0] in '34' else 'v4.34:fresh') in s
 for tag in ('before','after'):assert not json.loads(Path(n+'-'+tag+'.json').read_text())['issues']
 x=list(struct.iter_unpack('<9Q',p.with_suffix('.bin').read_bytes()[20:]))
 assert len(x)==6400 and all(0<a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done and c<=cs for a,b,c,d,gs,ge,cs,ce,done in x)
 r=[list(map(float,l.split())) for l in Path(n+'.txt').read_text().splitlines()]
 assert all(z[-1]==4 for z in r)
 for i in (0,1):
  start=int(re.search('STAGE '+str(i+1)+'91 (.+)',s)[1])
  end=max(x[800*j+400*i+399][-1] for j in range(8))
  a=[v[5] for v in r if start/1e9-.05<=v[5]<=end/1e9+.1]
  gaps=[(y-z)*1e3 for z,y in zip(a,a[1:])]
  print(n,i,'last queue first commit,all first done,wave ms,rate, intervals,max,over25.1',*[round((max(x[800*j+400*i][idx] for j in range(8))-start)/1e6,2) for idx in (0,-1)],round((end-start)/1e6,2),round(3200e9/(end-start)),len(gaps),round(max(gaps),2),sum(g>25.1 for g in gaps))
