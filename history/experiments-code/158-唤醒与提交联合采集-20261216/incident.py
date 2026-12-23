import struct,collections,json,sys
from pathlib import Path
MASK=(1<<32)-1
def records(data):
 magic,ver,cap,n,size,frozen,fault,_=struct.unpack_from('<8I',data)
 if (magic,ver,cap,size,len(data))!=(0x31535742,1,4096,40,163872):raise ValueError('header')
 for i,r in enumerate(struct.iter_unpack('<IIQIIIIII',data[32:])):
  if r[0] and r[0]==r[-1] and (r[0]-1)%cap==i and ((n-r[0])&MASK)<cap and r[2]:yield r
def merge(paths):
 events={}
 for p in paths:
  for r in records(p.read_bytes()):
   if events.setdefault(r[0],r)!=r:raise ValueError('same sequence with changed payload')
 ordered=sorted(events.values(),key=lambda r:r[0])
 gaps=[((b[0]-a[0]-1)&MASK,a[2],b[2]) for a,b in zip(ordered,ordered[1:]) if b[0]!=a[0]+1]
 return sorted(ordered,key=lambda r:r[2]),gaps
def report(rows,expected):
 for i,k,t,e,a,b,c,d,_ in rows:
  if k not in (4510,4511,4507,1078,5000,5001):continue
  print(i,t,e,k,hex(a),hex(b),c,d)
  if k!=4511 or e!=0:continue
  if (a&255)==1 or not b:raise ValueError('idle predicate')
  matches=[u for u in expected if -1<=t//1000-u<=250]
  print('matched Q4',matches,'reached cap',c>=d,'adjacent RCS decodes us',[(int((r[2]-t)/1000),r[4],hex(r[5])) for r in rows if r[1]==5071 and r[3]==0 and abs(r[2]-t)<5000000][:30])
if __name__=='__main__':
 d=json.load(open(sys.argv[1]))
 expected=[d['phase']['snapshot_ns']//1000-age for age,e,k,n in d['rare']['faultAgeModuloUs'] if e=='rcs' and k=='idleTimeout']
 rows,gaps=merge([Path(s) for s in sys.argv[2:]])
 print(len(rows),'gaps',len(gaps),'bounds',(rows[0][2],rows[-1][2]) if rows else None)
 report(rows,expected)
