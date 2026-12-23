from correlate import *
import csv
choices={r[0]:r for snap in ds for r in snap['choices']['rows']}
sel={z[0]:(key,z) for key,z in rows}
assert len(sel)==len(rows)
runs=list(jobs(ev[0]))
starts=[r[0] for r in runs]
ok=[t for i,t,k,u in d['q7']['display']['rows'] if k==6]
assert ok==sorted(ok)
begin=[t for i,t,k,u in d['q7']['display']['rows'] if k==2]
def case(i):
 y,end,ctx,w=matched[i]
 x=q[i][1]
 if q[i][2:4]!=[0,1] or ctx!=7 or w or end+1>=x or choices[i][4]!=1:return
 # reject simultaneous, ambiguous or unobserved pushes on this channel
 prev=next((r for r in reversed(Q[:i-Q[0][0]]) if r[3]==1),None)
 if not prev or choices[prev[0]][6] or sum(prev[1]-1<=p.begin/1000<=x+1 and p.arg in (7,9) for p in push)!=1:return
 idx=bisect_left(starts,x-1)
 if idx>=len(runs) or idx==0:return
 a,b,c=runs[idx]
 if c!=ctx or a-x>300 or (i+1 in q and b>q[i+1][1]+1):return
 if i in sel and sel[i][0]!=(7,0,1):return
 pa,pb,pc=runs[idx-1]
 if pb>x+1 or b<=a:return
 # estimate only the common interval with preceding CSB activity
 overlap=max(0,min(x,pb)-max(y,pa))
 j=bisect_left(ok,y)
 lag=ok[j]-ok[j-1] if 0<j<len(ok) else -1
 near=[z-y for z in begin if 0<=z-y<=2000]
 pd=choices[i-1][4] if (i-1 in choices and q[i-1][1]-1<=pa and pb<=x+1 and q[i-1][1]+300>=pa and q[i-1][3]==10 and pc==17) else 0
 return (i,x-y,b-x,b-y,pc,overlap,pd,lag,len(near),int(i in sel),int(any(u<b and y<v for u,v,c in cs)),x-pb)
z=[v for i in matched for v in [case(i)] if v]
if __name__=='__main__':
 with open(tag+'-block.csv','x') as f:
  out=csv.writer(f);out.writerow('seq wait_us after_us total_us prev overlap_us prev10depth check_gap_us nearby_submit q8 ccs slack_us'.split());out.writerows(z)
for g in (z,[r for r in z if r[9]]):
 for threshold in [0,2000,4000,8000]:
  a=[r for r in g if r[1]>=threshold]
  print('threshold',threshold,quant([r[1] for r in a]),'overlap>90%',Counter((r[4],min(r[6],2)) for r in a if r[5]>=r[1]*.9),'ccs',sum(r[10] for r in a),'gap>12.5',sum(r[7]>12500 for r in a),'lag',quant([r[11] for r in a]))
for r in sorted(z,key=lambda r:-r[1])[:6]:print('case',*[round(t) for t in r])
for depth in (1,2):
 a=[r for r in z if min(r[6],2)==depth]
 print('depth',depth,quant([r[1] for r in a]),'long',sum(r[1]>4000 for r in a))
for k in (1,2):
 t=[v for (ctx,tier,bit),v in rows if ctx==17 and bit==10 and min(choices[v[0]][4],2)==k]
 print('all ctx17 depth',k,quant([v[5] for v in t]),'long',sum(v[5]>4000 for v in t))
