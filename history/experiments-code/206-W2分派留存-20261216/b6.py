import struct
fields='decoded entered finished token slot incoming reason oldHi newHi type id channel before after valid sameOutput resynced outcome seal'.split()
labels=['pending','superseded','unmatched','refused','recheckFailed','patchedWaitReturned','nativeReturned']
def check(ok):
 if not ok:raise ValueError('bad B6 snapshot')
def decode(b):
 check(len(b)==720)
 m,v,w,n=struct.unpack_from('<4I',b)
 check((m,v,w)==(0x36435342,1,88) and n<=8)
 rows=[]
 for i in range(n):
  r=dict(zip(fields,struct.unpack_from('<3Q16I',b,16+i*w)))
  if not r['seal']:
   rows.append(dict(index=i+1,status='pending'));continue
  check(r['seal']==i+1 and r['token'] and r['decoded'] and r['slot']<6 and 1<=r['reason']<=5)
  s=r['outcome'];check(1<=s<=6 and r['valid'] in (0,1,3) and max(r['sameOutput'],r['resynced'])<=1)
  if s>=3:check(r['decoded']<=r['entered']<=r['decoded']+1000000 and r['finished']>=r['entered'])
  if s==1:check(not r['entered'] and not r['finished'])
  if s==2:check(r['entered'] and not r['finished'])
  if r['valid']:check(32<=r['channel']<=35)
  else:r['before']=None;r['channel']=None
  if r['valid']!=3:r['after']=None
  r['status']=labels[s];rows.append(r)
 return rows
if __name__=='__main__':
 import json,sys
 print(json.dumps(decode(open(sys.argv[1],'rb').read()),indent=2))
