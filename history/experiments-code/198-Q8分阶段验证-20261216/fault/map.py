import struct,sys
from pathlib import Path
def parse(b):
 assert len(b)==37648
 m,v,size,n=struct.unpack_from('<4I',b)
 assert (m,v,size)==(0x31504d57,1,2352)
 for i in range(min(16,n)):
  p=16+i*size
  seq,ch,ep,tid=struct.unpack_from('<4I',b,p)
  last,result,end,_=struct.unpack_from('<4I',b,p+2336)
  if seq!=end or not seq or seq>n or ch>=36 or ep!=last:continue
  if (seq-1 if seq<=4 else 4+(seq-5)%12)!=i or (seq>4 and n-seq>=12):continue
  def snap(q):
   stamp,=struct.unpack_from('<Q',b,q)
   lanes=list(struct.iter_unpack('<8I',b[q+8:q+1160]))
   edges={}
   for k,(mask,s,d,w,work,target,need,done) in enumerate(lanes):
    if mask!=31 or not w or target>=64 or not need or target==k:continue
    if not 0<(need-done)%2**32<2**31:continue
    if target<36 and (not (lanes[target][0]&1) or lanes[target][2]!=done):continue
    edges[k]=(target,need,done)
   return stamp,edges
  a,x=snap(p+16);z,y=snap(p+1176)
  if a and z>=a:yield seq,tid,ch,(z-a)/1e6,{k:e for k,e in x.items() if y.get(k)==e}
if __name__=='__main__':
 for row in sorted(parse(Path(sys.argv[1]).read_bytes())):print(row)
