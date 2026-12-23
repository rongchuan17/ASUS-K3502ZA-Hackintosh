from pathlib import Path
import struct,bisect,statistics as st,collections,re
def study(root,p):
 raw=p.read_bytes()
 size=struct.unpack_from('<5I',raw)[2]
 xs=list(struct.iter_unpack('<%dQ'%(size//8),raw[20:]))
 assert len(xs)==1600
 n=p.name[:2]
 ws=(root/(n+'.ws')).read_text().splitlines()
 assert ws[-1].startswith('END ')
 q=collections.defaultdict(set)
 for line in ws:
  t=line.split()
  if t[0]=='Q':q[t[2]].add(int(t[3]))
 ch=max(q,key=lambda k:len(q[k]))
 ts=sorted(q[ch])
 rr=[tuple(map(int,t[1:])) for t in map(str.split,ws) if t[0]=='R' and t[3]==ch]
 ticks=[float(t.split()[1])*1e9 for t in (root/(n+'.err')).read_text().splitlines() if t.startswith('T ')]
 spans=sorted((x[g],x[g+1]) for x in xs for g in (4,6))
 assert rr[0][0]<spans[0][0]<spans[-1][0]<rr[-1][0]
 g=[]
 end=0
 for s,e in spans:
  if end and s-end>0:g.append((end,s))
  end=max(end,e)
 hits=[]
 for a,b in g:
  if b-a<=1e6:continue
  inside=[t for t in ts if a<=t<b]
  reads=[t for t in rr if a<t[0]<=t[1]<b]
  # Counter updates inside the idle interval are bracketed by two complete samples.
  inc=reads[-1][4]-reads[0][4] if len(reads)>1 else None
  off=next((t-b for t in ts if t>=b),None)
  hits.append(((b-a)/1e6,len(inside),inc,off and off/1e6,any(a<=t<b for t in ticks)))
 return hits,len([t for t in ts if spans[0][0]<=t<=end]),sum(b-a for a,b in g if b-a>3e6)/(end-spans[0][0])
if __name__=='__main__':
 for i in [81,84,85]:
  root=next(Path('..').glob(str(i)+'-*'))
  rows=[];n=0;frac=[]
  for p in sorted(root.glob('?C-dual.bin')):
   a,b,c=study(root,p);rows+=a;n+=b;frac.append(c)
  print(i,n,round(st.mean(frac),3))
  for lo,hi in [(1,3),(3,5),(5,1000)]:
   r=[x for x in rows if lo<x[0]<=hi]
   k=[x[2] for x in r if x[2]!=None]
   print(lo,hi,len(r),'WS hits',sum(x[1] for x in r),'GPU increase/observed',sum(x>0 for x in k),len(k),'next WS median',round(st.median(x[3] for x in r if x[3]!=None),3),'ticks',sum(x[4] for x in r))
