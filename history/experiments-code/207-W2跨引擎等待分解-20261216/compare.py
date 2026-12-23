from classify import *
def describe(g):
 if not g:return []
 return [len(g)]+[[round(sorted(v)[int((len(v)-1)*p)]) for p in (.1,.5,.9)] for v in zip(*g)]
for k,n in collections.Counter(k for k,v in rows).most_common(4):
 r=[v for key,v in rows if key==k]
 v=[(z[5],z[6],z[7]) for z in r if not any(z[1]<y and x<z[3] for x,y,c in cs)]
 print(k,n,'free age,pre,span',describe(v))
print('csb raw, paired',[(k,len(ev[k]),len(list(jobs(ev[k])))) for k in range(3)])
print('choices',collections.Counter((r[2],r[3]) for r in q.values()).most_common(5))
