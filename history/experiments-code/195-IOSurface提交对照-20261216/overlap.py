import json,statistics as st,collections
a,d=[json.load(open(n+'.json')) for n in ('a-before','end')]
assert a['session']==d['session'] and not d['issues'] and not d['rare']['faultCount']
for k in ['perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs','rcs-q-no-progress','ccs-switch-wait-timeouts','async-ccs-defers','ccs-idlw']:
 print(k,d['counters'][k]-a['counters'][k])
long={(t,e):age for t,e,age,c in d['rare']['matches']}
print('long',long)
engines=collections.defaultdict(list)
for t,age,cb,e,done,change in d['phase']['events']:
 if not done or change:continue
 if age==16383:age=long[t,e]
 if age>=2000:engines[e].append((t-age,t,cb))
c=engines['ccs'];r=engines['rcs']
start=min(i for i,j,k in c);end=max(j for i,j,k in c)
print('CCS',len(c),start,end,'ages median/max',st.median(j-i for i,j,k in c),max(j-i for i,j,k in c),'callback median/max',st.median(k for i,j,k in c),max(k for i,j,k in c))
print('CCS same-engine overlaps',sum(x[1]>y[0] for x,y in zip(c,c[1:])))
for group in ([(x,y,k) for x,y,k in r if start<=x<y<=end],[(x,y,k) for x,y,k in r if end<x<y<=end+(end-start)],[(x,y,k) for x,y,k in r if x>end]):
 if not group:continue
 v=[max(min(y,j)-max(x,i) for i,j,k in c) for x,y,_ in group]
 print('RCS',len(group),'median',st.median(y-x for x,y,_ in group),'over 6 ms',sum(y-x>=6000 for x,y,_ in group),'overlap>=1ms',sum(z>=1000 for z in v),'fully inside',sum(i<=x<y<=j for x,y,_ in group for i,j,k in c))
for active in [True,False]:
 group=[(x,y) for x,y,k in r if start<=x<y<=end and any(i<=x<j for i,j,_ in c)==active]
 print('ccs_at_start',active,len(group),st.median(y-x for x,y in group),sum(y-x>=6000 for x,y in group))
print('CCS finishing while RCS active',sum(any(x<j<y for x,y,k in r) for i,j,_ in c))
for slow in [False,True]:
 pairs=[(y-j,j-x,y-x) for x,y,k in r for i,j,_ in c if start<=x<y<=end and i<=x<j and (y-x>=6000)==slow]
 print('slow',slow,len(pairs),'ccs ends first',sum(z>0 for z,a,b in pairs),'within100',sum(abs(z)<=100 for z,a,b in pairs),'medians gap,residual,rcs',*[st.median(col) for col in zip(*pairs)])
