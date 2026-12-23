import datetime,csv,statistics as st,collections,math,json
from pathlib import Path
lines=[z.split() for z in Path('live.txt').read_text().splitlines()]
h=next(z for z in lines if z[0]=='START')
when,start,a,b=map(int,h[1:5]);assert a==b==1 and h[5]=='link=0'
wall=lambda sec:datetime.datetime.fromtimestamp(when+sec).strftime('%H:%M:%S.%f')[:-3]
vs=[int(r[3]) for r in lines if r[0]=='V']
ticks=[int(r[1]) for r in lines if r[0]=='V']
temps=[int(r[3]) for r in lines if r[0]=='SEC']
assert len(vs)==4800
def series(i):return [(int(r[1]),int(r[3]),int(r[4])) for r in lines if r[0]=='Q' and int(r[2])==i]
q=series(0)
def timeline(rows):
 events=[]
 for u,v in zip(rows,rows[1:]):
  if v[1]<start:continue
  if u[1]!=v[1]:
   if events:events[-1]['next_gap']=(v[1]-u[1])/1e6
   events.append(dict(wall=wall((v[1]-start)/1e9),sec=(v[1]-start)/1e9,first_seen_ms=(v[0]-v[1])/1e6,gpu_same_stamp_ms=0.,last_update_ms=None,changes=0,next_gap=None))
  elif events and v[2]!=u[2]:
   e=events[-1];e['gpu_same_stamp_ms']+=(v[2]-u[2])/1e6;e['last_update_ms']=(v[0]-v[1])/1e6;e['changes']+=1
 return events
events=timeline(q)
with open('windowserver.csv','w') as f:
 w=csv.DictWriter(f,fieldnames=list(events[0]));w.writeheader();w.writerows(events)
print('40s',len(vs),'ticks; max callback interval',max(y-x for x,y in zip(ticks,ticks[1:]))/1e6)
def pct(y,k):return sorted(y)[math.ceil(len(y)*k)-1] if y else 0
for a,b in [(0,8),(16,22),(27,31),(38,40),(0,40)]:
 part=[u for u in events if a<=u['sec']<b and u['next_gap']!=None]
 print('window',wall(a),wall(b),'temperature',min(temps[a:b]),max(temps[a:b]),'ticks',len([y for y in ticks if a*1e9<=y-start<b*1e9]))
 for k in ['next_gap','gpu_same_stamp_ms','last_update_ms']:
  x=[y[k] for y in part if y[k]!=None]
  print(k,len(x),'median / p95 / max',*(round(pct(x,g),3) for g in [.5,.95,1]),'>=200',sum(u>=200 for u in x))
 same=[u for u in part if u['changes']==1 and u['first_seen_ms']<5 and u['last_update_ms']<u['next_gap'] and abs(u['gpu_same_stamp_ms']-u['last_update_ms'])<5]
 if same:print('same stamp, one GPU time change, within 5 ms',len(same),'gpu sum/interval sum',round(sum(u['gpu_same_stamp_ms'] for u in same)/sum(u['next_gap'] for u in same),3))
 if a==27:
  for u in part:print(u['wall'],*[round(u[k],2) if u[k]!=None else '-' for k in ('first_seen_ms','gpu_same_stamp_ms','last_update_ms','next_gap')],u['changes'])
  for c in (1,4,5):
   z=series(c);print('queue',c,'gpu-time inc in window ms',round(sum(v[2]-u[2] for u,v in zip(z,z[1:]) if a*1e9<=v[0]-start<b*1e9)/1e6,2))
