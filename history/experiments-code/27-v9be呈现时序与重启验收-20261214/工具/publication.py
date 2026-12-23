"""Measure publication period and emulate an unsynchronized 1 Hz reader for all start phases."""
import csv,pathlib,statistics as st,bisect
j=pathlib.Path(__file__).resolve().parents[1]/'证据'
s=list(csv.DictReader((j/'publication.csv').open()))
# First sample is an old snapshot of unknown age.
a=[{k:float(v) for k,v in row.items()} for row in s[1:]]
ts=[x['t'] for x in a]
dt=[y-x for x,y in zip(ts,ts[1:])]
assert len(a)>=25 and min(dt)>0
assert all(y['tick']-x['tick']==10 and y['rcs']>=x['rcs'] and y['bcs']>=x['bcs'] for x,y in zip(a,a[1:]))
print('periods',len(dt),'min/median/mean/max',*[round(v,5) for v in (min(dt),st.median(dt),st.mean(dt),max(dt))])
print('RCS/s BCS/s CPU%',*[round((a[-1][k]-a[0][k])/(ts[-1]-ts[0])/(10 if k=='cpu_ms' else 1),3) for k in ['rcs','bcs','cpu_ms']])
for duration in [1,10,20]:
 ratios=[];same=0;maxgap=0
 for i in range(int((ts[-1]-ts[0]-duration)*50)):
  t=ts[0]+i/50
  x=bisect.bisect_right(ts,t)-1;y=bisect.bisect_right(ts,t+duration)-1
  gap=y-x
  same+=gap==0;maxgap=max(maxgap,gap)
  ratios.append((ts[y]-ts[x])/duration)
 print('window',duration,'possible starts',len(ratios),'same publication',same,'max steps',maxgap,'elapsed/window min/max',round(min(ratios),3),round(max(ratios),3))
