"""Read-only v9av epoch v2 decoder. Timestamps use the driver's monotonic domain."""
import struct,json,plistlib,subprocess as sp
d=plistlib.loads(sp.check_output(['ioreg','-a','-l','-d','1']))
w=(d[0] if isinstance(d,list) else d)['asus-wake-epoch-v1']
magic,version,capacity,n,size,c0,c1,total,bcs,non=struct.unpack_from('<10I',w)
assert (magic,version,capacity,size)==(0x50454b57,2,16,176)
out=dict(version=version,bytes=len(w),entries=n,callbackCounts=[c0,c1],timeouts=[total,bcs,non],epochs=[])
fmt='<2I2Q4IQ4IQ4IQ6I2Q10I'
keys='begin epoch start endTime prev target result releaseReason releaseNs planeSurface holdArmed skipMask firstBcsIdx firstBcsNs firstStamp firstCsbIdx firstCsbLo firstCsbType firstCsbNs faultIdx faultLo faultType latestIdx latestLo latestType faultNs timeoutNs timeoutIdx submitted returned cached pendingBcsIdx pendingSub pendingRet pendingCache reserved end'.split()
assert struct.calcsize(fmt)==size and len(keys)==len(struct.unpack(fmt,bytes(size)))
for i in range(max(n-capacity,0),n):
 pos=len(w)-capacity*size+i%capacity*size
 r=dict(zip(keys,struct.unpack_from(fmt,w,pos)))
 assert r['begin']==r['epoch']==r['end']==i+1
 del r['planeSurface']
 out['epochs'].append(r)
print(json.dumps(out,indent=2))
