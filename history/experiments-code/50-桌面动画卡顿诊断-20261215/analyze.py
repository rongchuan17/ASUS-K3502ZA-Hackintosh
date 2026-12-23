from pathlib import Path
import sys,collections,math,statistics as st,datetime
q=collections.defaultdict(list);v=[];clients={};temps=[]
for line in Path(sys.argv[1]).read_text().splitlines():
 s=line.split()
 if s[0]=='CLIENT':clients[int(s[1])]=s[5]
 if s[0]=='START':wall,t0,a,b=map(int,s[1:5]);print(line)
 if s[0]=='SEC':temps.append(int(s[3]))
 if s[0]=='Q' and len(s)==5:
  n,i,t,g=map(int,s[1:]);q[i].append((n,t,g))
 if s[0]=='V':v.append(list(map(int,s[1:])))
 if s[0]=='END':t1=int(s[1])
def metrics(t):
 d=sorted((y-x)/1e6 for x,y in zip(t,t[1:]) if y>x)
 if not d:return 'n/a'
 return 'n=%s median=%.3f p95=%.3f p99=%.3f max=%.3f >=12.5/20/50=%d/%d/%d'%(len(d),st.median(d),d[math.ceil(.95*len(d))-1],d[math.ceil(.99*len(d))-1],d[-1],sum(z>=12.5 for z in d),sum(z>=20 for z in d),sum(z>=50 for z in d))
if v:
 for i in (0,1,2):print('CV',i,metrics([x[i] for x in v]))
print('temp',min(temps),max(temps))
for i,items in q.items():
 print(i,clients[i],metrics([x[1] for x in items[1:]]),'gpu-ms',round((items[-1][2]-items[0][2])/1e6,2))
print('seconds  queue  count  delta_gpu_ms  dt_median_ms  dt_p95_ms  max_dt_ms')
for k in range(len(temps)):
 tick=t0+k*1000000000
 s=[]
 for i,items in q.items():
  u=[(y[1]-x[1])/1e6 for x,y in zip(items,items[1:]) if tick<=y[0]<tick+1e9 and y[1]>x[1]>=t0]
  g=sum((y[2]-x[2])/1e6 for x,y in zip(items,items[1:]) if tick<=y[0]<tick+1e9)
  if u:s.append('%d %3d %5.1f %4.1f %4.1f %5.1f'%(i,len(u),g,st.median(u),sorted(u)[math.ceil(.95*len(u))-1],max(u)))
 print(datetime.datetime.fromtimestamp(wall+k).strftime('%H:%M:%S'),*s,sep=' | ')
