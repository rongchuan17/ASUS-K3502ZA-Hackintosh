from pathlib import Path
s=Path('bound.py').read_text().split('  G[k].append')[0]
s=s.replace(' for x,k,v in run(n):',''' frames=[list(map(float,r.split())) for r in open(n+'.panel')]
 disp=d['q7']['display']['rows']
 for x,k,v in run(n):''')
exec(s+'''
  if len(pushes)!=1:continue
  a,b=pushes[0]
  f,=[r for r in frames if abs(r[5]*1e6-x)<=100]
  def delay(kind):
   r=[(t,c) for _,t,z,c in disp if z==kind and x-50<=t<x+2000]
   if len(r)==1 and r[0][1]!=None:return r[0][0]+r[0][1]-x
  G[k].append((a-x,delay(6),delay(3),delay(4),round(f[11]*1e6)-x,y-a,v[0]-(a-x)))
''')
for k,L in sorted(G.items()):
 print(k,len(L))
 for col in zip(*L):
  a=sorted(x for x in col if x!=None)
  if a:print(len(a),st.median(a),a[int(.95*len(a))],max(a))
