from pathlib import Path
import json,collections,statistics as st
groups=collections.defaultdict(dict)
for i in range(131,142):
 for path in sorted(Path('..').glob(str(i)+'-*/*.json')):
  if not path.name.endswith(('-after.json','-ready.json','-before.json','boot.json','steady.json')):continue
  d=json.loads(path.read_text())
  if 'choices' not in d or d.get('issues') or d.get('rare',{}).get('faultCount'): continue
  rows=groups[d['session']]
  for x in d['choices']['rows']:
   if x[0] in rows:assert x==rows[x[0]]
   rows[x[0]]=x
for session,rows in groups.items():
 print(session,len(rows),collections.Counter((x[2],x[3]) for x in rows.values() if x[2]==0).most_common(10))
 stats=collections.Counter(); gaps=collections.defaultdict(list);examples=[]
 for i,x in rows.items():
  if x[2]!=0:continue
  y=rows.get(i+1)
  if not y or not 0<=y[1]-x[1]<=50000:continue
  stats[(x[3],x[4]>1,x[6],y[2]>0)]+=1
  j=i+1
  while j in rows and rows[j][2] and rows[j][1]-x[1]<50000:j+=1
  if j not in rows or rows[j][2] or not 0<=rows[j][1]-x[1]<50000:continue
  if x[3]==1:
   gaps[x[6],y[2]>0].append(rows[j][1]-x[1])
   if x[6] and y[2]:examples.append((rows[j][1]-x[1],j-i-1,x,y,rows[j]))
 print(stats.most_common(20))
 for k,v in gaps.items():print(k,len(v),st.median(v),sorted(v)[int(.95*len(v))],sum(a>8333 for a in v))
 for x in sorted(examples,reverse=True)[:3]:print(x)
