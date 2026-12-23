import json,glob,collections,bisect,statistics as st
D=sorted([json.load(open(f)) for f in glob.glob('*.json') if open(f).read().endswith('}\n')],key=lambda d:d['time'])
unique={};sums=collections.Counter()
for d in D:
 q=d['choices'];r=q['rows']
 assert not d['issues'] and d['session']==D[0]['session']
 for row in r:
  assert unique.setdefault(row[0],row)==row
 print(d['time'][11:19],q['count'],q['count']-d['counters']['q1-selected'],q['excluded'],len(q['repeats']),sum(x[6] for x in r),d['rare']['faultCount'])
print('unique',len(unique),'remains',sum(x[6] for x in unique.values()),'peer',sum(x[3]!=x[5] for x in unique.values()),'depth>1',sum(x[4]>1 for x in unique.values()))
print(collections.Counter((r[2],r[3]) for r in unique.values()).most_common(12))
for f in sorted(glob.glob('w*.json')):
 if not open(f).read().endswith('}\n'):continue
 q=json.load(open(f))['choices']['rows']
 stamps=sorted(set(int(l.split()[4])/1000 for l in open(f[:-4]+'ws') if l.startswith('R ') and l.split()[3]=='0'))
 print(f,len(stamps))
 for k in collections.Counter(tuple(x[2:4]) for x in q).most_common(3):
  t=[x[1] for x in q if tuple(x[2:4])==k[0] and stamps[0]<x[1]<stamps[-1]]
  if not t:continue
  delta=[u-stamps[bisect.bisect_right(stamps,u)-1] for u in t]
  print(k[0],len(delta),round(st.median(delta)),[sum(a<=x<a+500 for x in delta) for a in (0,1500,3000,4500)])
