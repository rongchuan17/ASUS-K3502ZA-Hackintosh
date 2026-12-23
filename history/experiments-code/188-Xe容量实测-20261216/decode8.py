import struct
def decode(raw):
 v=struct.unpack('<4099Q',raw)
 first,end,ns=v[0],v[-2],v[-1]
 if first>end or not ns:raise ValueError('invalid snapshot')
 now=ns//1000
 rows=[]
 for i in range(max(end-4096,0),first):
  w=v[1+i%4096]
  if not w or w>>54!=(i>>12)%1024:continue
  age=(now-((w>>18)&0xfffffffff))%(1<<36)
  if age>min(now,60000000):continue
  us=w&2047;cost=(w>>11)&63
  rows.append((i,now-age,us if us<2047 else None,cost if cost<63 else None,bool(w&(1<<17))))
 return rows
if __name__=='__main__':
 b=open('fixture.bin','rb').read()
 expected=[(400000+i,2**36-2048+i,i if i<2047 else None,i%64 if i%64<63 else None,bool(i%2)) for i in range(4096)]
 assert decode(b)==expected
 v=list(struct.unpack('<4099Q',b))
 v[1+400000%4096]^=1<<54
 assert decode(struct.pack('<4099Q',*v))==expected[1:]
 v[-2]+=67
 assert decode(struct.pack('<4099Q',*v))==expected[67:]
 print('4096 timestamps, saturation, rollover, overwritten & stale slots PASS')
