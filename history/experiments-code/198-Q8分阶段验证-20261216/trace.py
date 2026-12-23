from pathlib import Path
import struct,collections,sys
def trace(p):
 raw=(p/'bcs-wake-source-v1.bin').read_bytes()
 magic,v,cap,n,stride,fr,ch,_=struct.unpack_from('<8I',raw)
 assert magic==0x31535742 and v==fr==1 and stride==40
 records=sorted(struct.iter_unpack('<IIQIIIIII',raw[32:]))
 assert [r[0] for r in records]==[r[-1] for r in records]==list(range(n-cap+1,n+1))
 ui=(p/'ui-timeout-v1.bin').read_bytes();first=struct.unpack_from('<Q',ui,40)[0]
 for eng in (0,1,2):
  jobs=[]
  for l,r in zip(records,records[1:]):
   if l[1]==5070 and r[1]==5071 and l[3:5]==r[3:5] and l[3]==eng:
    lo,hi=l[5:7];kind=r[5]
    jobs.append((l[2],l[4],kind,(lo>>15)&2047,(hi>>15)&2047,(r[6]>>5)&2047))
  if not jobs:continue
  print(p,eng,len(jobs),'unpaired',sum(z[1]==5070 and z[3]==eng for z in records)-len(jobs),'nonseq',sum((a[1]+1)%6!=b[1] for a,b in zip(jobs,jobs[1:])), 'types',collections.Counter(x[2] for x in jobs),'till timeout ms',(first-jobs[-1][0])/1e6)
  if eng==1:
   print('ccs tail',jobs[-3:]);print('1->24',collections.Counter((a[2],b[2],a[3]==b[4]==b[5]) for a,b in zip(jobs,jobs[1:]) if a[2]==1))
for f in sys.argv[1:]:trace(Path(f))
