"""Read only three existing IORegistry root data properties. No GPU workload."""
from pathlib import Path
import argparse,ctypes as c,time,struct,json,os,hashlib,datetime
root=Path(__file__).resolve().parents[1]
keys={'timeout-stranded-diag-v1':(1344,0x31445354),'ui-timeout-v1':(2848,0x31474955),'gpu-reset-v1':(3104,0x31525047)}
get=struct.unpack_from
def decode(tag,b):
 size,magic=keys[tag]
 assert len(b)==size and get('<II',b)==(magic,1)
 n=get('<I',b,12)[0]
 rows=[]
 if tag.startswith('timeout-'):
  assert get('<I',b,8)[0]==80
  for i in range(max(0,n-16),n):
   v=get('<Q18I',b,64+80*(i%16))
   rows.append(dict(zip('ns index engine sent done bank flag empty pending wait bound target needed peer satisfied head tail wake valid'.split(),v),paused=bool(v[-1]&16)))
 else:
  s=get('<I',b,16)[0]
  assert s==(352 if tag.startswith('ui-') else 384) and n<=8
  for i in range(n):
   o=32+i*s
   if get('<I',b,o)[0]!=i+1 or get('<I',b,o+(348 if s==352 else 376))[0]!=i+1:continue
   def slots(off):return ''.join('1' if x else '-' for x in get('<4Q',b,o+off))
   if s==352:
    rows.append(dict(index=get('<I',b,o+4)[0],before=get('<4I',b,o+72),after=get('<4I',b,o+152),active=get('<4I',b,o+240),occupied=slots(200),calls=get('<I',b,o+344)[0],nonnull=bool(get('<Q',b,o+336)[0])))
   else:
    rows.append(dict(own_sib_flags_did_ex=get('<5I',b,o+4),streams=[dict(valid_bank_csb_flag=get('<4I',b,o+j),occupied=slots(j+24),progress=get('<Q',b,o+j+56)[0]) for j in range(56,376,64)]))
 return {'next':n,'records':rows,'sha256':hashlib.sha256(b).hexdigest()}
def live(seconds):
 io=c.CDLL('/System/Library/Frameworks/IOKit.framework/IOKit')
 cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
 P,U,L=c.c_void_p,c.c_uint,c.c_long
 def fn(lib,name,ret,*args):
  f=getattr(lib,name);f.argtypes=args;f.restype=ret;return f
 entry=fn(io,'IORegistryGetRootEntry',U,U)(0)
 if not entry:raise RuntimeError('root unavailable')
 fetch=fn(io,'IORegistryEntryCreateCFProperty',P,U,P,P,U)
 string=fn(cf,'CFStringCreateWithCString',P,P,c.c_char_p,U)
 release=fn(cf,'CFRelease',None,P)
 kind=fn(cf,'CFGetTypeID',L,P)
 dataType=fn(cf,'CFDataGetTypeID',L)()
 length=fn(cf,'CFDataGetLength',L,P)
 ptr=fn(cf,'CFDataGetBytePtr',P,P)
 folder=root/'captures'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
 folder.mkdir(mode=0o700,parents=True)
 print(folder,flush=True)
 end=time.monotonic()+seconds
 last={}
 try:
  while True:
   for tag in keys:
    key=string(None,('asus-'+tag).encode(),0x08000100)
    try:obj=fetch(entry,key,None,0)
    finally:release(key)
    if not obj:continue
    try:
     if kind(obj)!=dataType or length(obj)!=keys[tag][0]:raise ValueError(tag)
     b=c.string_at(ptr(obj),length(obj))
    finally:release(obj)
    if b==last.get(tag):continue
    prefix=folder/(str(time.time_ns())+'-'+tag)
    with prefix.with_suffix('.bin').open('xb') as f:
     f.write(b);f.flush();os.fsync(f.fileno())
    obs=decode(tag,b)
    prefix.with_suffix('.json').write_text(json.dumps(obs,indent=2))
    print(tag,obs['next'],flush=True);last[tag]=b
   if time.monotonic()>=end:break
   time.sleep(1)
 finally:fn(io,'IOObjectRelease',U,U)(entry)
 if not last:raise RuntimeError('no matching root properties')
if __name__=='__main__':
 ap=argparse.ArgumentParser()
 arg=ap.add_mutually_exclusive_group(required=True)
 arg.add_argument('--offline',type=Path)
 arg.add_argument('--seconds',type=int)
 a=ap.parse_args()
 if a.offline:
  print(json.dumps({k:decode(k,(a.offline/(k+'.bin')).read_bytes()) for k in keys},indent=2))
 elif 0<=a.seconds<=300:live(a.seconds)
 else:ap.error('0..300 seconds')
