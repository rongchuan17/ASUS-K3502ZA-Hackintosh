from timeline import *
surface=[];detail=[];calls=collections.Counter()
for th,a,b,s,e,f,l,k in parse(p/'main.spin'):
 if th!=1:break
 for i,z in enumerate(f):
  if 'w_tex_dev_ios +' in z:
   surface.append((s/1000,e/1000,b-a+1))
   detail.append((s/1000,e/1000,"create_surface" in f[i-1]))
   calls[tuple(x.split(' +')[0][:60] for x in f[i-3:i])]+=b-a+1
print(calls.most_common(4))
for dur in [2000,4000,6000]:
 for long in (False,True):
  data=[r for r in rows if (r[0]>=3)==long]
  hits=[sum(count for s,e,count in surface if r[-2]-r[1]-r[2]-dur<=s<=e<r[-2]-r[1]-r[2]) for r in data]
  print('before',dur,long,len(data),sum(v>0 for v in hits),sum(hits))
for long in (False,True):
 for dur in [4000,6000]:
  c=collections.Counter()
  for r in rows:
   if (r[0]>=3)!=long:continue
   start=r[-2]-r[1]-r[2]
   window=max(start-dur,t[bisect.bisect_left(t,r[-2])-1])
   c[tuple(sorted(set(create for s,e,create in detail if window<=s<=e<start)))]+=1
  print(long,dur,c)
for long in (False,True):
 drift=[int(round(t[bisect.bisect_left(t,r[-2])]-r[-2])) for r in rows if (r[0]>=3)==long]
 print('queue time minus push',long,len(drift),st.median(drift),st.quantiles(drift,n=4))
