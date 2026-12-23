import struct
def decode(raw):
 a,h,d,s,c,*v=struct.unpack('<261Q',raw)
 rows=[]
 for w in v:
  if not w:continue
  e=w&7;level=(w>>4)&3;age=(w>>6)&262143
  if e>=6 or not level or not 6000<=age<=250000:raise ValueError('bad GT1 event')
  rows.append([w>>24,e,age,[None,600,1050,'other'][level],(w>>3)&1])
 return dict(decisions=a,heavy=h,drops=d,stale=s,changed=c,records=rows)
if __name__=='__main__':
 x=decode(open('sample.bin','rb').read())
 assert x['changed']==100717 and x['stale']==18 and len(x['records'])==256
 for eng in range(6):
  for age in [6000,250000]:
   for level in (1,2,3):
    for hit in range(2):
     w=((2**40-1)<<24)|(age<<6)|(level<<4)|(hit<<3)|eng
     r=decode(struct.pack('<261Q',w,*([0]*4),w,*([0]*255)))['records']
     assert r==[[2**40-1,eng,age,[None,600,1050,'other'][level],hit]]
 print('PASS 72 boundaries and full sample ring')
