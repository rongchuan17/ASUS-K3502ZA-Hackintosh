import sys,collections,statistics as st,json
for name in sys.argv[1:]:
 d=json.load(open(name+'-after.json'))
 v=sorted(set(round(float(l.split()[5])*1e6) for l in open(name+'.panel') if float(l.split()[5])>0))
 q=d['q6']['rows'];assert all(x[0]+1==y[0] and x[1]<=y[1] for x,y in zip(q,q[1:]))
 print(name,len(v)-1,sum(y-x>12500 for x,y in zip(v,v[1:])),max(y-x for x,y in zip(v,v[1:])))
 for j in [-2,-1,0,1]:
  groups=collections.defaultdict(list)
  for a,b in zip(v,v[1:]):
   if not q[0][1]+16666<a<q[-1][1]-16666:continue
   z=[x for x in q if a+8333*j<=x[1]<a+8333*(j+1)]
   groups[b-a>12500].append([sum(x[2]==0 for x in z),sum(x[4]=='empty' for x in z),sum(x[4]=='no_credit_unprobed' for x in z),int(len(z)==0),int(len(z)>0 and all(x[4]=='empty' for x in z))])
  for k,g in sorted(groups.items()):print(j,k,len(g),*[round(st.mean(col),3) for col in zip(*g)])
