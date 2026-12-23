from decode7 import *
for k,n,num in [('push',4096,4096),('display',2048,262144)]:
 raw=open(k+'.bin','rb').read();d=decode(raw,k)
 assert d['begin']==d['end']==num and not d['excluded']
 for i,t,kind,c in d['rows']:
  assert c==3 and kind==(1 if k=='push' else [2,5,3,4,2,6,3,4][i%8])
 assert d['rows'][0][1]<d['rows'][-1][1]
 if k=='push':assert d['rows'][0][1]<1<<36<d['rows'][-1][1]
 b=bytearray(raw);struct.pack_into('<Q',b,8,0)
 assert decode(b,k)['excluded']==1
 struct.pack_into('<Q',b,(n+1)*8,num+n)
 assert not decode(b,k)['rows']
for start in (1,2**36-1,2**36+1,2**40):
 for cost in (0,1,32766,32767,99999):
  b=bytearray(4099*8);struct.pack_into('<QQ',b,0,1,((start%(1<<36))<<18)|(min(cost,32767)<<3)|1)
  struct.pack_into('<QQ',b,4097*8,1,(start+cost)*1000)
  assert decode(b,'push')['rows']==[[0,start,1,cost if cost<32767 else None]]
print('decode PASS')
