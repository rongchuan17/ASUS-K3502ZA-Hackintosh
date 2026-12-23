import plistlib,struct,json,subprocess,collections
r=plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg','-a','-l','-d','1']))
if isinstance(r,list):r=r[0]
def ints(b,pos,n): return struct.unpack_from('<%dI'%n,b,pos)
def ns(b,pos):return struct.unpack_from('<Q',b,pos)[0]
buf=r['asus-ui-timeout-v1']
magic,v,cap,n,size,busy=ints(buf,0,6)
assert (magic,v,cap,size,busy)==(0x31474955,1,8,352,0)
out={'ui':[]}
for i in range(min(n,cap)):
 p=32+i*size
 assert ints(buf,p,1)[0]==ints(buf,p+348,1)[0]==i+1
 row=dict(index=ints(buf,p+4,1)[0],activeCalls=ints(buf,p+344,1)[0])
 for key,off in [('before',8),('after',88)]:
  row[key]=dict(time_ns=ns(buf,p+off),**dict(zip('valid count min max submitted returned cached'.split(),ints(buf,p+off+48,7))))
 row['active']=dict(zip('valid engine current descriptorEngine'.split(),ints(buf,p+168+72,4)))
 out['ui'].append(row)
for k in ('asus-bcs-recent-v1','asus-bcs-wake-source-v1','asus-bcs-recent-batch-v1'):
 b=r[k];batch='batch' in k
 magic,v,cap,n,size,freeze,idx,stamp=ints(b,0,8)
 assert (magic,v,size)==((0x39424342,2,344) if batch else (0x31535742,1,40))
 records=[]
 for i in range(max(0,n-cap),n):
  p=(48 if batch else 32)+size*(i%cap)
  seq,code=ints(b,p,2)
  if not seq==i+1==ints(b,p+(80 if batch else 36),1)[0]:continue
  row=dict(ns=ns(b,p+8),code=code)
  if batch:row.update(zip(["stamp","index"],ints(b,p+16,2)))
  if not batch:row['engine']=ints(b,p+16,1)[0]
  if code==9000 and not batch:row.update(zip(['index','submitted','returned'],ints(b,p+20,3)))
  records.append(row)
 out[k]=dict(n=n,frozen=freeze,idx=idx,valid=len(records),tail=records[-12:],last_by_code={i['code']:i['ns'] for i in records})
 if batch:out[k]['fault_stamp']=stamp
print(json.dumps(out,indent=2))
