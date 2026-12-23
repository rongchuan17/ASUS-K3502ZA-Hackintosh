from decode import *
def read(tag):return Path('证据/mock-'+tag+'.bin').read_bytes()
b=read('global')
r=list(decode(b))
assert r==list(decode(read('recent')))
assert [a['reason'] for a in r]==['stable','active','active','active','pointer','expired','expired']
assert r[0]['native']==[24,12] and r[0]['last']==[0x3ff8018,0x60000] and r[0]['polls']==3
assert r[4]['ptr']==[17]*3 and r[5]['native']==None and r[6]['native']==[0x888,6]
assert all(x['slot']==1 and x['incoming']==12 and x['initial']==[0x3ff801c,0x30004] for x in r)
def off(i):return 32+40*((i-1)%4096)
for i,val in [(off(4095),0),(off(4097)+4,0),(off(4098)+28,0),(20,2),(off(4098)+32,17)]:
 c=bytearray(b);struct.pack_into('<I',c,i,val)
 try:list(decode(c))
 except ValueError:continue
 raise AssertionError(i)
c=bytearray(b)
reorder=[0,4,1,5,2,6,3,7]
for i,j in enumerate(reorder):
 x=off(4095+i);y=off(4095+j)
 c[x+4:x+36]=b[y+4:y+36]
assert list(decode(c))==r
for p in ['52-*/证据','58-*/现场']:
 for name in ['trace','recent']:
  assert not list(decode(next(Path('..').glob(p+'/'+name+'.bin')).read_bytes()))
print('7 synthetic anomalies across wrap, global == recent, interleaving, 5 invalid rings, 4 historical negative controls passed')
