import struct
from pathlib import Path
def decode(data):
 if len(data)!=1616:raise ValueError('size')
 m,v,size,n=struct.unpack_from('<4I',data)
 if (m,v,size)!=(0x32534343,1,200) or n>8:raise ValueError('header')
 rows=[]
 for j in range(n):
  p=16+j*200
  seq,ch,epoch,tid=struct.unpack_from('<4I',data,p)
  final,end=struct.unpack_from('<II',data,p+192)
  if seq!=end or seq!=j+1 or ch>=36:raise ValueError('publication')
  def sample(q):
   time,prog,*fields=struct.unpack_from('<8Q6I',data,q)
   words=fields[:6];head,wp,bank,bits,status,pad=fields[6:]
   if status>3 or pad:raise ValueError('status')
   s=dict(time=time,status=status)
   if status!=3:return s
   if not time or bank>1 or bits>15:raise ValueError('invalid observation')
   s.update(progress=prog,head=head,wpRaw=wp,bank=bank,occupied=bits,entries=[f'{w:016x}' for w in words])
   return s
  before,after=sample(p+16),sample(p+104)
  same=epoch==final and before['status']==after['status']==3 and before['time']<=after['time']
  rows.append(dict(sequence=seq,channel=ch,epoch=epoch,timeout=tid,comparable=same,before=before,after=after))
 return rows
if __name__=='__main__':
 b=Path('fixture.bin').read_bytes();r=decode(b)
 assert len(r)==8 and all(x['comparable'] and x['before']['head']==4 and x['after']['wpRaw']==5 for x in r)
 for offset,value in [(0,0),(12,9),(16,0),(20,36),(16+192+4,0),(32+80,4),(32+72,2),(32+76,16)]:
  buf=bytearray(b);struct.pack_into('<I',buf,offset,value)
  try:decode(buf)
  except ValueError:continue
  raise AssertionError(offset)
 for offset,value in [(16+192,1),(32+80,2)]:
  buf=bytearray(b);struct.pack_into('<I',buf,offset,value)
  assert not decode(buf)[0]['comparable']
 print('W2 fixture, malformed and incomplete records PASS')
