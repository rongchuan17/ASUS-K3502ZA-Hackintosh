import statistics as st,collections
data=collections.defaultdict(list)
for s in open('bench.log'):
 v,r,m,t=s.split()
 if int(r):data[v,m].append(float(t))
assert len(data)==6
for k,x in sorted(data.items()):
 assert len(x)==12
 print(k,round(st.median(x),1),min(x),max(x))
