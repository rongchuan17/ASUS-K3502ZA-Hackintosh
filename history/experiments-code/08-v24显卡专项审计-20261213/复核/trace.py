"""Single read, aggregate only. Never store batch contents, pointers or raw memory."""
import plistlib,struct,subprocess,collections,json,datetime
r=plistlib.loads(subprocess.check_output(['ioreg','-a','-l','-d','1']))
if type(r)==list:r=r[0]
ts=datetime.datetime.now().astimezone().isoformat()
v=r['asus-bcs-wake-source-v1']
magic,ver,n,pos,size,frozen,_,_=struct.unpack_from('<8I',v)
assert (magic,ver,n,size)==(0x31535742,1,4096,40)
entries=[struct.unpack_from('<IIQ6I',v,32+40*i) for i in range(n)]
ok=[i for i in entries if i[0]==i[-1] and i[0] and ((pos-i[0])&0xffffffff)<n]
b=r['asus-bcs-batch-v8']
assert struct.unpack_from('<3I',b)==(0x38424342,1,1)
def field(i):return struct.unpack_from('<I',b,32+i)[0]
out=dict(ts=ts,events_written=pos,committed=len(ok),window_ms=(max(e[2] for e in ok)-min(e[2] for e in ok))/1e6,frozen=frozen,top=collections.Counter(e[1] for e in ok).most_common(8),batch=dict(committed=field(0)==field(80)!=0,status=field(4),stamp=field(16),index=field(20),ctx=field(24),declared=field(40),copied_bytes=field(44),stable=field(68)))
print(json.dumps(out,indent=2))
