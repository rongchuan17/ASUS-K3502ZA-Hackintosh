from correlate import *
choices={r[0]:r for snap in ds for r in snap['choices']['rows']}
def inspect(i):
 x=q[i][1];u=matched[i][0]
 print('inspect',i,'delay',x-u)
 def f(t):return round(t-x)
 data=[]
 for v in Q:
  if u-2000<v[1]<x+1000:data.append((v[1],'pick',v[0],v[2:5],choices[v[0]][4:8]))
 for p in push:
  if u-2000<p.begin/1000<x+1000:data.append((p.begin/1000,'push',p.arg))
 for k in range(3):
  for a,b,c in jobs(ev[k]):
   if u-2000<b and a<x+1000:data.append((a,'rcb'[k],c,round(b-a),f(b)))
 for z in d['q7']['display']['rows']:
  if u-2000<z[1]<x+1000:data.append((z[1],'display',z[2]))
 for t,*r in sorted(data):print(f(t),*r)
print('ccs',cs,[p for p in e if p.engine==1])
print('longest')
for bit in (1,10):
 z=sorted([(round(q[i][1]-t),i,ctx,choices[i][4]) for i,(t,end,ctx,w) in matched.items() if q[i][3]==bit],reverse=True)
 print(bit,z[:12])
 for dt,i,ctx,depth in z[:2]:
  inspect(i)
