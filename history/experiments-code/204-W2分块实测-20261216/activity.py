import struct,collections,sys,json
from pathlib import Path
from statistics import median
def records(path):
 raw=Path(path).read_bytes();assert len(raw)%163872==0
 merged={}
 for offset in range(0,len(raw),163872):
  b=raw[offset:offset+163872]
  magic,v,cap,n,size,fr=struct.unpack_from('<6I',b)
  assert (magic,v,cap,size)==(0x31535742,1,4096,40)
  for i,r in enumerate(struct.iter_unpack('<IIQIIIIII',b[32:])):
   k=r[0]
   if not k or not n-cap<k<=n or k!=r[-1] or (k-1)%cap!=i:continue
   assert merged.setdefault(k,r)==r
 assert len(merged)==max(merged)-min(merged)+1
 return merged
def events(path):
 m=records(path);ev=collections.defaultdict(list)
 for i in sorted(m):
  l=m[i]
  if l[1]!=5070 or l[3]>2:continue
  r=m.get(i+1)
  if not r or r[1]!=5071 or r[3:5]!=l[3:5]:continue
  ev[l[3]].append((l[2]/1000,l[4],r[5],(l[5]>>15)&2047,(l[6]>>15)&2047,(r[6]>>5)&2047))
 return ev
def jobs(ev):
 for a,b in zip(ev,ev[1:]):
  if a[2]!=1 or b[2]!=24 or (a[1]+1)%6!=b[1] or not a[3]==b[4]==b[5] or a[0]>=b[0]:continue
  yield a[0],b[0],a[3]
if __name__=='__main__':
 for path in sys.argv[1:]:
  print(path)
  ev=events(path)
  for k in (0,1,2):
   a=list(jobs(ev[k]));print(k,len(ev[k]),len(a),collections.Counter(c for s,t,c in a).most_common(4))
  for x,y,c in jobs(ev[0]):
   for i,j,k in jobs(ev[1]):
    if i<x<j and j-i>2000:print('overlap',c,k,round(x-i),round(j-x),round(y-j))
