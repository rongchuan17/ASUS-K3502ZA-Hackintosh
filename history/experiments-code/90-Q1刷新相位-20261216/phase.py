from pathlib import Path
import bisect,struct,re,math,statistics as st
for folder in [81,84,85,86,89,90]:
 rows=[]
 for f in sorted(next(Path('..').glob(str(folder)+'-*')).glob('?C-dual.bin')):
  data=list(struct.iter_unpack('<9Q' if folder<86 else '<13Q',f.read_bytes()[20:]))
  ticks=[float(x.split()[1])*1e9 for x in f.with_name(f.name[:2]+'.err').read_text().splitlines() if x.startswith('T ')]
  def phase(t):
   i=bisect.bisect_right(ticks,t)
   if not 0<i<len(ticks) or ticks[i]-ticks[i-1]>1e7:return None
   return (t-ticks[i-1])/(ticks[i]-ticks[i-1])
  last=0
  for s,e in sorted((x[g],x[g+1]) for x in data for g in (4,6)):
   if last and s-last>0 and None not in (phase(s),phase(last)):rows.append(((s-last)/1e6,phase(last),phase(s)))
   last=max(last,e)
 for lo,hi in [(0,1),(1,3),(3,5),(5,100)]:
  t=[x for x in rows if lo<x[0]<=hi]
  print(folder,lo,hi,len(t),*[ [sum(int(x[j]*8)==b for x in t) for b in range(8)] for j in (1,2)])
