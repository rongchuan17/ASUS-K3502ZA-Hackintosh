from arrival import *
raw=[list(map(int,l.split()[1:])) for l in open(tag+'.log') if l.startswith('POWER ')]
def summary(t,r):
 if not r:return
 print(t,len(r),*[round(median(c),2) for c in zip(*r)])
print('samples',len(raw),'temp',min(z[2] for z in raw),median(z[2] for z in raw),max(z[2] for z in raw),'floor',collections.Counter(z[-2] for z in raw))
windows=[]
for v,w in zip(raw,raw[1:]):
 a,b=v[0]/1000,w[0]/1000
 assert b>a and v[3]==w[3]
 watts=[((w[k]-v[k])%2**32)*1e6/((b-a)*2**v[3]) for k in (4,5,6)]
 seen=[z for z in high if a<=z[1] and z[3]<b]
 def free(z):
  i=bisect.bisect_right(ct,z[1])-1
  return i>=0 and z[1]>=cs[i][1] and i+1<len(cs) and z[3]<=ct[i+1]
 normal=[z[5] for z in seen if free(z)]
 over=[z for z in seen if z[-1]-z[-2]>=2000]
 dur=[y-x for x,y,c in cs if a<=x<y<b and y-x>=2000]
 windows.append((a,b,v[2],*watts,len(normal),median(normal) if normal else 0,len(over),median([z[5] for z in over]) if over else 0,len(dur),median(dur) if dur else 0))
print('all temp pkg ia gt #free free #over over #ccs ccs')
summary('all',[r[2:] for r in windows])
for lo,hi in ((0,80),(80,90),(90,110)):
 summary(str(lo),[r[2:] for r in windows if lo<=r[2]<hi and r[6]>=3])
for k in [3,4,5]:
 s=sorted([r for r in windows if r[6]>=3],key=lambda x:x[k])
 summary(str(k)+' low',[r[2:] for r in s[:len(s)//3]])
 summary(str(k)+' high',[r[2:] for r in s[-(len(s)//3):]])
with open(tag+'.csv','w') as f:
 print('start_us,end_us,temperature,package_W,IA_W,GT_W,free_n,free_us,overlap_n,overlap_us,CCS_n,CCS_us',file=f)
 for r in windows:print(*r,sep=',',file=f)
profile();paired();forward()
