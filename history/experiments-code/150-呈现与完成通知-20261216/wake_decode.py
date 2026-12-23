import struct,glob,collections,json,statistics as st
from pathlib import Path
def parse(path):
 data=Path(path).read_bytes()
 magic,version,cap,n,size,frozen,fault,_=struct.unpack_from('<8I',data)
 assert (magic,version,size,len(data),frozen)==(0x31535742,1,40,32+40*cap,0)
 rows=sorted(r for i,r in enumerate(struct.iter_unpack('<IIQIIIIII',data[32:])) if r[0]==r[-1]!=0 and (r[0]-1)%cap==i and n-cap<r[0]<=n)
 return rows
if __name__=='__main__':
 for p in glob.glob('../149-*/*wake-source-v1.bin')+glob.glob('*wake-source-v1.bin'):
  rows=parse(p);q=json.load(open(p[:-19]+'.json'))['phase']
  print(Path(p).name,(q['snapshot_ns']-rows[0][2])/1e6,collections.Counter((r[3],r[5]) for r in rows if r[1]==5071).most_common(6))
