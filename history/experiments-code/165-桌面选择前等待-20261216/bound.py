from pathlib import Path
exec(Path('prior.py').read_text().split('g=collections')[0])
G=collections.defaultdict(list)
for n in datasets():
 d=json.load(open(n+'-after.json'));q=d['q6']['rows'];p=d['q7']['push']
 assert not p['excluded'] and not d['q6']['excluded']
 assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
 seq=sorted((t,t+c) for _,t,k,c in p['rows'] if c!=None)
 for x,k,v in run(n):
  if v[2]==None:continue
  y=x+v[2]
  candidates=[r for r in q if r[1]==y]
  if len(candidates)!=1 or candidates[0][-1]==None:continue
  duration=candidates[0][-1]
  old=[t-c-1 for _,t,_,_,reason,state,c in q if x<=t<y and reason=='empty' and c!=None]
  if not old:continue
  low=max(old)
  if low<=seq[0][0] or y>=seq[-1][0]:continue
  pushes=[(a,b) for a,b in seq if b>=low and a<=y+1]
  G[k].append((y-low,len(pushes),y-pushes[0][0] if len(pushes)==1 else None,low-x,duration))
for k,L in sorted(G.items()):
 print(k,len(L),collections.Counter(r[1] for r in L))
 for col in zip(*L):
  a=sorted(x for x in col if x!=None)
  if a:print(len(a),st.median(a),a[int(.95*len(a))],max(a))
