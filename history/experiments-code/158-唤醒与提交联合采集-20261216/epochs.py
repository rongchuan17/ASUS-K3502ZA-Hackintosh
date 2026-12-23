import json,struct,sys
from pathlib import Path
def parse(b):
 assert len(b)==4456 and struct.unpack_from('<3I',b)==(0x50454b57,3,16)
 total,size=struct.unpack_from('<II',b,12)
 assert size==256
 for n in range(max(1,total-15),total+1):
  pos=360+(n-1)%16*256
  begin,key,start,end,prev,target,result,release,plane,surf,armed,skip,idx,bcs,stamp,cidx,lo,typ,csb=struct.unpack_from('<IIQQIIIIQIIIIQIIIIQ',b,pos)
  if not begin==key==n==struct.unpack_from('<I',b,pos+252)[0] or not end:continue
  yield n,start,end,release,plane,armed,skip,idx,bcs,cidx,typ,csb
if __name__=='__main__':
 d=json.load(open(sys.argv[2]))
 for n,start,end,release,plane,armed,skip,idx,bcs,cidx,typ,csb in parse(Path(sys.argv[1]).read_bytes()):
  dt=lambda t:round((t-end)/1e6,4) if t else None
  print(n,'wake ms',-dt(start),'plane',release,dt(plane),armed,skip,'BCS',idx,dt(bcs),'BCS CSB',cidx,typ,dt(csb))
  for age,eng,reason,e in d['rare']['faultAgeModuloUs']:
   if n%65536==e:print(n,eng,reason,dt((d['phase']['snapshot_ns']//1000-age)*1000))
