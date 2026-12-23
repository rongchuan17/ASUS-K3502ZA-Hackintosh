"""Decode a future CSB1 snapshot. Only committed rows and fields with valid bits."""
from pathlib import Path
import json,struct,sys
def decode(b):
 if len(b)!=1296:raise ValueError('size')
 magic,version,size,n=struct.unpack_from('<4I',b)
 if (magic,version,size)!=(0x31504352,1,160) or n>8:raise ValueError('ABI')
 def view(pos):
  ns,v,target,needed,*fields=struct.unpack_from('<Q16I',b,pos)
  if v&~31 or (v and (not ns or target>=24 or not needed)):raise ValueError('invalid fields')
  y=dict(time_ns=ns,valid=v)
  if ns:y.update(target=target,needed=needed)
  for j,(name,mask) in enumerate(zip('sent done wait work tiers head tail csbHead writer lo hi prevLo prevHi'.split(),[1,1,2,2,4,8,8,16,16,16,16,16,16])):
   if v&mask:y[name]=fields[j]
  return y
 out=[]
 for j in range(n):
  off=16+j*160
  a,ep=struct.unpack_from('<2I',b,off);ep2,z=struct.unpack_from('<2I',b,off+152)
  if not a==z==j+1:raise ValueError('uncommitted')
  l,r=view(off+8),view(off+80)
  same=bool(ep==ep2 and l['valid']&r['valid']&1 and l['time_ns']<=r['time_ns'] and all(l[k]==r[k] for k in ('target','needed','sent','done')))
  out.append(dict(seq=a,epoch=ep,endEpoch=ep2,before=l,after=r,same_stamp_tuple=same))
 return out
if __name__=='__main__':print(json.dumps(decode(Path(sys.argv[1]).read_bytes()),indent=2))
