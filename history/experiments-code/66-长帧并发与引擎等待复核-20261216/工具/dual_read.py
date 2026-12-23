import struct,sys,json
from pathlib import Path
def read(b):
 magic,v,size,q,count=struct.unpack_from('<5I',b)
 if (magic,v,size)!=(0x31444352,1,72) or not (1<=q<=8 and 5<=count<=4096) or len(b)!=20+size*q*count:
  raise ValueError('bad dual header or length')
 for i,(a,b,c,d,gs,ge,cs,ce,done) in enumerate(struct.iter_unpack('<9Q',b[20:])):
  if not (0<a<=b<=c<=d<=done and a<=gs<=ge<=done and c<=cs<=ce<=done):
   raise ValueError('invalid timestamps at %d'%i)
  yield {'queue':i//count,'idx':i%count,'compute_commit_ms':(d-c)/1e6,'render_end_minus_commit_return_ms':(ge-d)/1e6,
         'compute_start_minus_render_end_ms':(cs-ge)/1e6,'post_ms':(done-max(ge,ce))/1e6}
def test():
 hdr=struct.pack('<5I',0x31444352,1,72,1,5)
 def sample(cs):return struct.pack('<9Q',1,2,3,4,5,10,cs,15,16)
 b=hdr+sample(12)*4+sample(8)
 rows=list(read(b))
 assert sum(x['compute_start_minus_render_end_ms']<0 for x in rows)==1
 for bad in [b[:-1],hdr+sample(0)*5,b'\0'*20+b[20:]]:
  try:list(read(bad))
  except ValueError:continue
  raise AssertionError
 print('dual synthetic ordering, truncation, zeros, invalid header passed')
if __name__=='__main__':
 if sys.argv[1:]==['--test']:test()
 else:
  for p in sys.argv[1:]:
   rows=list(read(Path(p).read_bytes()))
   print(json.dumps(dict(file=p,pairs=len(rows),suspect=[x for x in rows if x['compute_start_minus_render_end_ms']<0 or x['compute_commit_ms']>=250 or x['render_end_minus_commit_return_ms']>0])))
