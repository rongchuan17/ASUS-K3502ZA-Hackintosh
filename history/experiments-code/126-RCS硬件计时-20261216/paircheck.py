import json,statistics as st,collections
d=json.load(open('d-after.json'));assert not d['issues']
ev=d['phase']['events']
pairs=collections.defaultdict(dict)
for l in open('d.txt'):
 *_,x,y,i,k,t,r,ks,ke,s,gs,ge,c,f,status=map(int,l.split())
 assert status==4 and bool(x)==(i%4 in (0,3))
 cand=[v for u,v,w,e,ok,new in ev if e=='rcs' and ok and not new and t/1000<u<c/1000+100 and abs(u-c/1000)<1000 and v<16383 and w<4095]
 if len(cand)==1:pairs[k,i//2][bool(x)]=(cand[0],(ge-gs)/1000,(c-t)/1000)
for k in [64,96]:
 rows=[a for (j,i),a in pairs.items() if j==k and len(a)==2]
 print(k,len(rows))
 for col in range(3):
  print(*[st.median(a[q][col] for a in rows) for q in (False,True)],st.median(a[True][col]-a[False][col] for a in rows))
