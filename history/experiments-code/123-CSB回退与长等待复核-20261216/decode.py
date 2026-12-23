import struct,sys,json,subprocess,re
from pathlib import Path
def decode(raw):
 count,kp,page,reverse,*rest=struct.unpack('<517Q',raw)
 now=rest.pop()
 rows=[]
 for w in rest:
  if not w:continue
  eng=w&3
  us=(w>>2)&1048575
  assert eng<3 and us>=3000
  age=(now//1000-(w>>22))%(1<<42)
  end=now//1000-age
  if age>60000000:continue
  rows.append([end-us,end,['rcs','ccs','bcs'][eng],us==1048575])
 return dict(count=count,null_pmap=kp,invalid_page=page,reverse_mismatch=reverse,snapshot_ns=now,intervals_us=sorted(rows))
if __name__=='__main__':
 if sys.argv[1:]==['test']:
  for t in [23456789,(1<<42)+123]:
   for e in range(3):
    for d in [3000,5000,50001,1048575]:
     w=(((t-200)%(1<<42))<<22)|(d<<2)|e
     a=decode(struct.pack('<517Q',1,0,1,0,w,*([0]*511),t*1000))
     assert a['intervals_us']==[[t-200-d,t-200,['rcs','ccs','bcs'][e],d==1048575]]
  print('24 boundary and wrap checks PASS')
 else:
  s=subprocess.check_output(['/usr/sbin/ioreg','-lw0'],text=True)
  v,=re.findall(r'"xe-q2-trace" = <([0-9a-fA-F]+)>',s)
  print(json.dumps(decode(bytes.fromhex(v))))
