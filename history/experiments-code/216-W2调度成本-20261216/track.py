import json,collections,sys,glob
from pathlib import Path
from statistics import median
from unpack import decode
def profile(src):
 ds=[decode(p.read_bytes()) for p in sorted(src.glob('[0-9]*.bin'))] if src.is_dir() else [json.load(open(src))]
 def merged(key):
  z={}
  for s in ds:
   for v in s[key]['rows']:assert z.setdefault(v[0],v)==v
  return z
 q=merged('q6');b=merged('choices')
 print(src,'n',len(q),'range',max(q)-min(q)+1,'gaps',max(q)-min(q)+1-len(q))
 assert all(v[-1]!=None for v in q.values())
 def stats(g):
  a=sorted(v[-1] for v in g)
  return [len(g),int(median(a)*10)/10,a[int(len(a)*.95)],a[int(len(a)*.99)],max(a),sum(a),sum(v>=100 for v in a)] if a else []
 print('total median p95 p99 max sum >=100',stats(list(q.values())))
 for (tier,bit),n in collections.Counter(tuple(v[2:4]) for v in q.values()).most_common(5):
  z=[v for v in q.values() if v[2:4]==[tier,bit]]
  print(tier,bit,stats(z), 'peer,remain,depth>1',*[sum(f(b[v[0]]) for v in z) for f in [lambda r:r[5]!=r[3],lambda r:r[6],lambda r:r[4]>1]])
 print('preference', collections.Counter(v[4] for v in q.values()))
 print('backlog->late',sum(b[i][6] and b[i][7] and b[i+1][2:4]==b[i][2:4] and b[i+1][5]!=b[i][3] for i in b if i+1 in b))
if __name__=='__main__':
 for n in (207,209,210,211,214):profile(next(Path('..').glob(str(n)+'-*/a')))
 profile(Path('pre.json'))
