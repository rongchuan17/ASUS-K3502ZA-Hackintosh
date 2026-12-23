"""Decode pairs of Q9 snapshots. A recorded wait is an encoding, not proof of a stall."""
import struct,collections,bisect
from pathlib import Path
N=8192
H=struct.Struct('<4I2Q');R=struct.Struct('<QQIIII')
Event=collections.namedtuple('Event','seq begin end kind engine ch arg value')
def header(blob):
 if len(blob)!=H.size+N*R.size:raise ValueError('size')
 magic,v,n,w,issued,drops=H.unpack_from(blob)
 if (magic,v,n,w)!=(0x39514558,1,N,R.size) or issued>=1<<63:raise ValueError('header')
 return issued,drops
def pair(a,b):
 lo,dl=header(a);hi,dh=header(b)
 if hi<lo or hi-lo>=N or dh!=dl:raise ValueError('noncontiguous snapshots')
 events={}
 for i in range(max(1,hi-N+1),lo+1):
  pos=H.size+((i-1)%N)*R.size
  r=R.unpack_from(a,pos)
  if r[0]!=i or r!=R.unpack_from(b,pos):continue
  seq,t,d,m,arg,val=r
  kind=m&255;eng=(m>>8)&255;ch=m>>16
  if (not t or d==0xffffffff or t+d>=1<<64 or not 1<=kind<=4 or eng>2 or
      (ch!=255 if kind==4 else ch>=64) or (kind in (2,3) and arg) or (kind==4 and val)):
   raise ValueError('invalid event')
  events[i]=Event(seq,t,t+d,kind,eng,ch,arg,val)
 return events
def merge(pairs):
 rows={};drops=None;prev=0
 for a,b in pairs:
  lo,d=header(a)
  if lo<prev or drops not in (None,d):raise ValueError('regression or lost calls')
  drops=d;prev=header(b)[0]
  for i,r in pair(a,b).items():
   if rows.setdefault(i,r)!=r:raise ValueError('conflicting record')
 if not rows or len(rows)!=max(rows)-min(rows)+1:raise ValueError('missing sequence')
 return [rows[i] for i in sorted(rows)]
def batches(events):
 # Restrict the inference to disjoint calls on one ring and exactly
 # one unambiguous Push inside Submit on the corresponding engine.
 per=collections.defaultdict(list);push=[[],[],[]];owner=collections.defaultdict(list)
 for v in sorted(events,key=lambda v:(v.begin,v.seq)):
  if v.kind==4:push[v.engine].append(v)
  else:per[v.ch].append(v)
 times=[[v.begin for v in lane] for lane in push]
 matches={}
 for v in events:
  if v.kind!=3:continue
  ts=times[v.engine]
  block=push[v.engine][bisect.bisect_left(ts,v.begin):bisect.bisect_right(ts,v.end)]
  hits=[p for p in block if p.end<=v.end and p.seq<v.seq]
  for p in hits:owner[p.seq].append(v.seq)
  if len(block)==len(hits)==1:matches[v.seq]=hits[0]
 out=[]
 for ch,lane in per.items():
  prev=None;group=[];stop=0;bad=False
  for v in lane:
   if v.begin<stop:bad=True
   stop=max(stop,v.end)
   if v.kind!=3:group.append(v);continue
   p=matches.get(v.seq)
   if (prev and not bad and p and len(owner[p.seq])==1 and prev.engine==v.engine
       and all(a.engine==v.engine and prev.seq<a.seq<v.seq for a in group)):
    out.append((v,p,tuple(a for a in group if a.kind==1),tuple(a for a in group if a.kind==2)))
   prev=v;bad=stop>v.end;group=[]
 return sorted(out,key=lambda g:g[0].begin)
def edges(events):
 stamps=collections.defaultdict(list)
 for r in events:
  if r.kind==2:stamps[r.ch,r.value].append(r)
 for sub,push,waits,writes in batches(events):
  for w in waits:
   options=stamps[w.arg,w.value]
   yield sub,push,w,options[0] if len(options)==1 else None
def read():
 import reader as r
 key=r.string(None,b'asus-xe-q9-v1',0x08000100)
 if not key:raise RuntimeError('property name')
 try:
  obj=r.get(r.root,key,None,0)
  if not obj:raise RuntimeError('Q9 unavailable')
  try:
   if r.kind(obj)!=r.dataType or r.length(obj)!=262176:raise ValueError('property ABI')
   return r.c.string_at(r.ptr(obj),r.length(obj))
  finally:r.release(obj)
 finally:r.release(key)
if __name__=='__main__':
 import sys
 pairs=[Path(p).read_bytes() for p in sys.argv[1:]]
 if len(pairs)%2:raise ValueError('expected pairs')
 ev=merge(zip(pairs[::2],pairs[1::2]))
 print('events',len(ev),'batches',len(batches(ev)))
 for sub,p,w,target in edges(ev):print(sub.engine,sub.ch,p.arg,w.arg,w.value,target.engine if target else None)
