import struct,plistlib,subprocess as sp,json
x=plistlib.loads(sp.check_output(['ioreg','-a','-l','-d','1']))
root=x[0] if isinstance(x,list) else x
def val(b,i,n=1):return struct.unpack_from('<'+'I'*n,b,i)
def ns(b,i):return struct.unpack_from('<Q',b,i)[0]
w=root['asus-wake-epoch-v1']
m,v,cap,n,size,a,b,c=val(w,0,8)
assert (m,v,cap,size)==(0x50454b57,1,16,112)
out=dict(entries=n,counts=[a,b,c],epochs=[],resets=[],ui=[])
head=len(w)-cap*size
for i in range(max(0,n-cap),n):
 p=head+i%cap*size
 assert i+1==val(w,p)[0]==val(w,p+104)[0]
 start=ns(w,p+8)
 def delta(pos):return round((ns(w,p+pos)-start)/1e6,4) if ns(w,p+pos) else None
 out['epochs'].append(dict(epoch=i+1,begin_ns=start,states=val(w,p+24,2),result=val(w,p+32)[0],end_ms=delta(16),plane_reason=val(w,p+36)[0],plane_ms=delta(40),bcs_idx=val(w,p+52)[0],bcs_ms=delta(56),stamp=val(w,p+64)[0],timeout_ms=delta(80)))
for name in ['asus-gpu-reset-v1','asus-ui-timeout-v1']:
 buf=root[name];m,v,cap,n,size=val(buf,0,5)
 for i in range(min(n,cap)):
  p=32+i*size
  if 'gpu' in name:
   assert val(buf,p)[0]==val(buf,p+size-8)[0]
   out['resets'].append(dict(engines=val(buf,p+4,2),flags=val(buf,p+12)[0],begin_ns=ns(buf,p+40),end_ns=ns(buf,p+48)))
  else:
   assert val(buf,p)[0]==val(buf,p+348)[0]
   out['ui'].append(dict(index=val(buf,p+4)[0],before_ns=ns(buf,p+8),before=val(buf,p+72,3),after_ns=ns(buf,p+88),after=val(buf,p+152,3)))
print(json.dumps(out,indent=2))
