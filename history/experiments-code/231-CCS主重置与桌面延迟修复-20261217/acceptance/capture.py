"""Read-only CCS2 capture. Root snapshots remain independent of IntelAccelerator reads."""
from pathlib import Path
import argparse, ctypes as c, datetime as dt, hashlib, json, os, struct, subprocess, sys, time
HERE=Path(__file__).resolve()
KEYS={'timeout-stranded-diag-v1':(1344,0x31445354),'ui-timeout-v1':(2848,0x31474955),'gpu-reset-v1':(3104,0x31525047)}
STAGE='Legacy Armed Rejected NoLoss Writing Verified ReadbackFailed ChangedAfterReplay'.split()
COUNTERS="""rec-resets gpu-reset-diag-count wake-timeout-count wake-last-timeout-idx
wake-last-timeout-submitted wake-last-timeout-returned wake-last-timeout-cached
ccs2-order ccs2-rcs-pending ccs2-rcs-complete ccs2-rcs-us
ccs-duplicate-null ccs-resume-notifies ccs-synthetic-retire-blocked
ccs-timeout-empty-mask ccs-timeout-repeated-mask ccs-timeout-invalid-mask
stranded-null-timeouts stranded-work-count stranded-wait-count stranded-wakes
stranded-busy-skip stranded-changed-skip stranded-notify-missing
rec-last-actions rec-sibreplays rec-sibrestores rec-exfix rec-pend-bankflip-skips
rec-ccs-hws-result rec-rcs-reset-ok rec-rcs-reset-fail rec-wa-reapplies
rec-on rec-ex-on rec-wa-reapply-on rec-sigmask wake-epoch
rcs-idle-wait-timeouts rcs-switch-wait-timeouts ccs-switch-wait-timeouts bcs-switch-wait-timeouts
perf-rb-submits-rcs perf-rb-submits-ccs perf-rb-submits-bcs gt-busy-pct gt-cur-floor-mhz""".split()
def now():return dt.datetime.now().astimezone().isoformat(timespec='milliseconds')

def decode(tag,b):
    size,magic=KEYS[tag]
    def get(fmt,offset):return struct.unpack_from('<'+fmt,b,offset)
    def word(offset):return get('I',offset)[0]
    if len(b)!=size or get('II',0)!=(magic,1):raise ValueError('ABI '+tag)
    n=word(12)
    rows=[]
    out=dict(next=n,records=rows,sha256=hashlib.sha256(b).hexdigest())
    if tag.startswith('timeout-'):
        if word(8)!=80:raise ValueError('stranded recordBytes')
        for i in range(max(0,n-16),n):
            v=get('Q18I',64+80*(i%16))
            names='ns index engine submitted returned bank flag empty pending wait bound target needed peer satisfied head tail wake valid'
            rows.append(dict(zip(names.split(),v),paused=bool(v[-1]&16),seq=i+1))
        return out
    s=word(16)
    if word(8)!=8 or s!=(352 if tag.startswith('ui-') else 384):raise ValueError('record layout')
    out.update(unpublished=[],beyond_capacity=max(0,n-8))
    for i in range(min(n,8)):
        o=32+i*s
        if word(o)!=i+1 or word(o+(348 if s==352 else 376))!=i+1:
            out['unpublished'].append(i+1)
            continue
        def slots(off):return ''.join('1' if x else '-' for x in get('4Q',o+off))
        if s==352:
            def stamp(j):
                return dict(ns=get('Q',o+j)[0],valid=word(o+j+48),submitted=word(o+j+64),
                            returned=word(o+j+68),cached=word(o+j+72))
            rows.append(dict(seq=i+1,index=word(o+4),before=stamp(8),after=stamp(88),
                             active=get('4I',o+240),occupied=slots(200),calls=word(o+344),
                             contexts=[get('4I',o+j) for j in (280,320)],nonnull=bool(get('Q',o+336)[0])))
        else:
            stage=word(o+380)
            r=dict(zip('own sib flags did ex snapHws sibHws rcu ccsReadback'.split(),get('9I',o+4)))
            r.update(seq=i+1,order=stage,stage=STAGE[stage] if stage<len(STAGE) else 'Unknown',
                     before_after_ns=get('2Q',o+40),streams={})
            for name,j in zip('ownBefore sibBefore ownAfterOrig sibAfterOrig sibAfterReplay'.split(),range(56,376,64)):
                r['streams'][name]=dict(valid_bank_csb_flag=get('4I',o+j),occupied=slots(j+24),progress=get('Q',o+j+56)[0])
            rows.append(r)
    return out

class Reader:
    def __init__(self,acc):
        io=c.CDLL('/System/Library/Frameworks/IOKit.framework/IOKit')
        cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        P,U,L=c.c_void_p,c.c_uint,c.c_long
        def fn(lib,name,ret,*args):
            f=getattr(lib,name);f.argtypes=args;f.restype=ret;return f
        if acc:
            match=fn(io,'IOServiceMatching',P,c.c_char_p)(b'IntelAccelerator')
            if not match:raise RuntimeError('no matching dictionary')
            self.entry=fn(io,'IOServiceGetMatchingService',U,U,P)(0,match)
        else:self.entry=fn(io,'IORegistryGetRootEntry',U,U)(0)
        if not self.entry:raise RuntimeError('no matching registry entry')
        self.drop=fn(io,'IOObjectRelease',U,U)
        self.fetch=fn(io,'IORegistryEntryCreateCFProperty',P,U,P,P,U)
        string=fn(cf,'CFStringCreateWithCString',P,P,c.c_char_p,U)
        self.release=fn(cf,'CFRelease',None,P)
        self.kind=fn(cf,'CFGetTypeID',L,P)
        self.data=fn(cf,'CFDataGetTypeID',L)()
        self.number=fn(cf,'CFNumberGetTypeID',L)()
        self.integer=fn(cf,'CFNumberGetValue',c.c_ubyte,P,L,P)
        self.length=fn(cf,'CFDataGetLength',L,P)
        self.ptr=fn(cf,'CFDataGetBytePtr',P,P)
        prefix='xe-' if acc else 'asus-'
        self.keys={k:string(None,(prefix+k).encode(),0x08000100) for k in (COUNTERS if acc else KEYS)}
        if not all(self.keys.values()):raise RuntimeError('CFString')
    def read(self,k):
        obj=self.fetch(self.entry,self.keys[k],None,0)
        if not obj:raise KeyError(k)
        try:
            if k in KEYS and self.kind(obj)==self.data and self.length(obj)==KEYS[k][0]:
                return c.string_at(self.ptr(obj),self.length(obj))
            val=c.c_int64()
            if k in COUNTERS and self.kind(obj)==self.number and self.integer(obj,4,c.byref(val)):
                return val.value%(1<<64)
            raise ValueError(k)
        finally:self.release(obj)
    def close(self):
        for k in self.keys.values():self.release(k)
        self.drop(self.entry)

def sample(folder,deadline,acc):
    reader=Reader(acc)
    last={}
    errors=0
    t=time.monotonic()
    try:
        with (folder/('counters.jsonl' if acc else 'root.jsonl')).open('x') as log:
            while True:
                row=dict(at=now(),errors={})
                data=row['xe' if acc else 'root']={}
                changed=False
                for key in reader.keys:
                    try:
                        v=reader.read(key)
                        if acc:data[key]=v;continue
                        if v!=last.get(key):
                            path=folder/(str(time.time_ns())+'-'+key+'.bin')
                            with path.open('xb') as f:
                                f.write(v);f.flush();os.fsync(f.fileno())
                            decoded=decode(key,v)
                            path.with_suffix('.json').write_text(json.dumps(decoded,indent=2))
                            print(now(),key,decoded['next'],decoded.get('unpublished',[]),flush=True)
                            last[key]=v
                            changed=True
                        data[key]=struct.unpack_from('<I',v,12)[0]
                    except (ValueError,KeyError) as e:row['errors'][key]=str(e)
                if acc:
                    summary={k:data.get(k) for k in COUNTERS if k.startswith('ccs2-') or k in ('rec-resets','wake-timeout-count','stranded-null-timeouts','ccs-duplicate-null','ccs-resume-notifies')}
                    if last!=summary:
                        print(now(),summary,'ccs',data.get('perf-rb-submits-ccs'),flush=True)
                        changed=True;last=summary
                if row['errors']:
                    errors+=1
                    if errors==1:print(now(),row['errors'],flush=True)
                row['end']=now()
                log.write(json.dumps(row)+'\n');log.flush()
                if changed:os.fsync(log.fileno())
                if time.monotonic()>=deadline or (folder/'stop').exists():break
                t=max(t+(2 if acc else 1),time.monotonic()+.1)
                time.sleep(max(0,min(deadline,t)-time.monotonic()))
    finally:reader.close()
    return int(bool(errors))

def live(seconds):
    folder=HERE.parent/'captures'/dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(mode=0o700,parents=True)
    print(folder,flush=True)
    deadline=time.monotonic()+seconds
    child=subprocess.Popen([sys.executable,'-I','-B',str(HERE),'--child',str(folder),str(deadline)])
    try:rc=sample(folder,deadline,False)
    finally:
        try:child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.terminate()
            print('Counters stalled, final read incomplete',flush=True)
            child.wait(timeout=4)
    print('status root/counters',rc,child.returncode,flush=True)
    return int(bool(rc or child.returncode))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    group=a.add_mutually_exclusive_group(required=True)
    group.add_argument('--seconds',type=int,choices=range(601),metavar='0..600')
    group.add_argument('--child',nargs=2,help=argparse.SUPPRESS)
    args=a.parse_args()
    if args.child:sys.exit(sample(Path(args.child[0]),float(args.child[1]),True))
    sys.exit(live(args.seconds))
