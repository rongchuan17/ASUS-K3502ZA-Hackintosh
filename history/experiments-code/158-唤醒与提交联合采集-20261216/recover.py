import struct,json,collections
from pathlib import Path
from epochs import parse
n,start,end,*_=list(parse(Path('live/end.epoch').read_bytes()))[-1]
zero=end//1000
v=struct.unpack('<642Q',Path('q4.bin').read_bytes());now=struct.unpack('<1032Q',Path('q3.bin').read_bytes())[-1]//1000
print(v[0],v[129],now)
data=[]
for w in v[130:]:
 if not w:continue
 e=w&3;age=(w>>2)&4194303;t=now-((now-(w>>24))%(1<<40))
 assert e<3 and age>=16383
 if 0<=t-zero<100000000 and age!=4194303:data.append((t,e,age))
d=json.load(open('live/late.json'))
assert all((t,['rcs','ccs','bcs'].index(e),u) in data for t,e,u,c in d['rare']['matches'] if t>=zero)
for i in range(3):
 r=sorted((t-zero,u) for t,e,u in data if e==i)
 print(i,len(r),collections.Counter(t//1000000 for t,u in r))
 print([(round(t/1e6,3),u) for t,u in r if u>50000])
