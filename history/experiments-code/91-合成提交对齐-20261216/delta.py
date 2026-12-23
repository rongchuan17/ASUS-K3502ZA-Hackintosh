from pathlib import Path
import collections,struct,statistics as st,bisect
def rows(p):
 raw=p.read_bytes()
 xs=list(struct.iter_unpack('<13Q' if struct.unpack_from('<I',raw,8)[0]==104 else '<9Q',raw[20:]))
 assert len(xs)==1600
 ws=p.with_name(p.name[:2]+'.ws').read_text().splitlines()
 q=collections.defaultdict(list)
 for line in ws:
  t=line.split()
  if t[0]=='Q':q[t[2]].append(tuple(map(int,t[1:2]+t[3:])))
 main=max(q.values(),key=lambda l:len(set(t[1] for t in l)))
 assert all(b[1]>=a[1] and b[2]>=a[2] for a,b in zip(main,main[1:]))
 stamps=sorted(set(t[1] for t in main))
 end=0
 for s,e in sorted((x[g],x[g+1]) for x in xs for g in (4,6)):
  a=end;end=max(end,e)
  if not a or s-a<=1e6:continue
  hits=stamps[bisect.bisect_left(stamps,a):bisect.bisect_left(stamps,s)]
  matched=None
  if len(hits)==1:
   t=hits[0]
   increments=[(b[0],b[2]-k[2]) for k,b in zip(main,main[1:]) if k[1]==b[1]==t and b[2]>k[2]]
   if len(increments)==1:
    obs,g=increments[0]
    matched=((t-a)/1e6,(s-t)/1e6,g/1e6,(s-t-g)/1e6,(obs-s)/1e6)
  yield (s-a)/1e6,len(hits),matched

for ids in [(81,84,85),(91,)]:
 for lo,hi in [(1,3),(3,5),(5,100)]:
  xy=[(a,m[2]) for i in ids for p in next(Path('..').glob(str(i)+'-*')).glob('?C-dual.bin') for a,k,m in rows(p) if lo<a<=hi and m]
  d=[y-x for x,y in xy]
  print(ids,lo,len(xy),'median gap, GPU increment, difference, within 1ms',round(st.median(x for x,y in xy),3),round(st.median(y for x,y in xy),3),round(st.median(d),3),sum(abs(x)<1 for x in d))
