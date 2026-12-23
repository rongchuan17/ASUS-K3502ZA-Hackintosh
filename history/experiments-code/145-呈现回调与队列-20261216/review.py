import json,sys,collections,statistics as st
rows={}
for f in sys.argv[1:]:
 d=json.load(open(f+'.json'))
 assert d['session']==json.load(open('boot.json'))['session'] and not d['issues'] and not d['observations'] and not d['rare']['faultCount']
 print(f,len(d['q6']['rows']),d['q6']['excluded'],d['gt1']['changed'])
 for r in d['q6']['rows']:
  assert rows.setdefault(r[0],r)==r
print('unique',len(rows),collections.Counter((r[2],r[4]) for r in rows.values()))
print('tier0',collections.Counter(x[3] for x in rows.values() if x[2]==0))
for k in [0,2]:
 v=sorted(x[6] for x in rows.values() if x[2]==k and x[6]!=None)
 if v:print('eval',k,st.median(v),v[int(.95*len(v))],max(v),sum(t>=1000 for t in v))
z=collections.defaultdict(list)
for i,r in rows.items():
 if r[4]!='no_credit_unprobed' or i+1 not in rows:continue
 y=rows[i+1]
 z[y[4],y[5]>>12].append(y[1]-r[1])
for k,v in z.items():print('after zero',k,len(v),min(v),st.median(v),max(v))
