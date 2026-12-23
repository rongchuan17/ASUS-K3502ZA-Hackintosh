import struct,json,collections,statistics
from pathlib import Path
a,b=[json.load(open(p+'.json')) for p in ('start','end')]
assert a['session']==b['session'] and not a['issues'] and not b['issues']
v=struct.unpack('<642Q',Path('xe-q4-trace.bin').read_bytes())
m,n=a['rare']['longCount'],b['rare']['longCount']
assert v[129]==n and n-m<=512 and v[0]==0
lo,hi=[j['trace']['snapshot_ns']//1000 for j in (a,b)]
assert hi<1<<40
rows=[]
for i in range(m,n):
 w=v[130+i%512];t=w>>24;u=(w>>2)&4194303;k=w&3
 assert lo<t<=hi and k<3 and 16383<=u<4194303
 rows.append((t-u,t,k))
print('window us',lo,hi,'count',collections.Counter(k for x,y,k in rows))
r,c=([z[:2] for z in rows if z[2]==k] for k in [0,1])
for group in (r,c):
 assert all(y<=s for (x,y),(s,t) in zip(group,group[1:]))
 print('duration median,max',statistics.median(y-x for x,y in group),max(y-x for x,y in group))
def overlap(shift):
 return [(s,t,x,y) for s,t in r for x,y in c if x<t+shift and s+shift<y]
o=overlap(0)
print('intersections',len(o))
for s,t,x,y in o:
 print('rcs start,ccs start,age R/C,start offset,end offset',s,x,t-s,y-x,s-x,t-y)
print('abs end<=100',sum(abs(t-y)<=100 for s,t,x,y in o))
print('shifted abs end<=100',collections.Counter(sum(abs(t+j*8333-y)<=100 for s,t,x,y in overlap(j*8333)) for j in range(-100,101) if j))
print('new counts', {k:b['counters'][k]-v for k,v in a['counters'].items() if k.startswith(('perf-rb-submits','q1-ccs-','async-ccs-defers'))})
