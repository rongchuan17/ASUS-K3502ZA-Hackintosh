from pathlib import Path
import struct,decode3,decode4,decode5,decode6,decode7,decode8
def decode(data):
 chunks=[];i=0
 for size in [1032,642,2051,2050,4099,2051,4099]:
  chunks.append(data[i:i+8*size]);i+=8*size
 if len(data)!=i:raise ValueError('size')
 a,b,c,d,e,f,g=chunks
 times=[struct.unpack_from('<Q',z,len(z)-8)[0] for z in [a,c,e,f,g]]
 if times!=sorted(times) or times[-1]-times[0]>50000000:raise ValueError('publication transition')
 phase=decode3.decode(a);rare=decode4.decode(b,phase);choices=decode5.decode(c)
 q6=decode6.match(d,choices)
 q7=dict(push=decode7.decode(e,'push'),display=decode7.decode(f,'display'))
 q8=decode8.decode(g)
 return dict(phase=phase,rare=rare,choices=choices,q6=q6,q7=q7,q8=q8)
if __name__=='__main__':
 for p in sorted(Path('natural').glob('*.bin')):
  b=p.read_bytes();d=decode(b)
  print(p,d['phase']['calls'],len(d['q6']['rows']),len(d['q7']['display']['rows']),len(d['q8']),sum(x[3]=='ccs' for x in d['phase']['events']))
  for bad in (b[:-1],b+b'X',b[:-8]+bytes(8)):
   try:decode(bad)
   except ValueError:continue
   raise AssertionError()
