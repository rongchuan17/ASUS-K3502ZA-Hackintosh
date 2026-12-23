import ast,json,statistics as st
for n in 'abcd':
 d=json.load(open(n+'-after.json'))
 print(n,d['issues'],d['observations'],d['rare']['faultCount'],max(ast.literal_eval(next(l for l in open(n+'.log') if l.startswith('samples'))[8:])))
z=[]
for n in 'cd':
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 for i in range(4,24,2):
  a,b=sorted(r[i:i+2],key=lambda x:x[13])
  assert a[13]==0 and b[13]==1
  z.append([(f(b)-f(a))/1000 for f in [lambda x:x[19]-x[15],lambda x:x[20]-x[14],lambda x:x[19]-x[14],lambda x:x[15]-x[14]]])
for q in zip(*z):print(len(q),sum(x<0 for x in q),*[round(f(q)) for f in [min,st.median,st.mean,max]])
