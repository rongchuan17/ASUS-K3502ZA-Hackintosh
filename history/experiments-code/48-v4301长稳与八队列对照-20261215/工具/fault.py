from pathlib import Path
import struct,json,re,hashlib
P=Path(__file__).resolve().parents[1]/'证据'
p=P/'现场'
def read(path,magic,size,n):
    b=(p/(path+'.bin')).read_bytes()
    h=struct.unpack_from('<8I',b)
    assert h[:3]==(magic,1,n) and h[4]==size and len(b)==32+n*size
    return h,[b[32+j*size:32+(j+1)*size] for j in range(n)]
def get(b,pos,fmt):return struct.unpack_from('<'+fmt,b,pos)
h,t=read('timeout',0x31474955,352,8)
assert h[3]==2 and h[5]==0
out={}
timeouts=[]
for i,b in enumerate(t[:h[3]]):
    seq,ch=get(b,0,'II')
    result,calls,end=get(b,336,'QII')
    before,after=[get(b,j,'6Q8I') for j in (8,88)]
    active=get(b,168,'9Q4I')
    fst,snd=[get(b,j,'3Q4I') for j in (256,296)]
    assert i+1==seq==end and before[0]<after[0] and before[6]&after[6]&15==15
    timeouts.append(dict(seq=seq,channel=ch,before_ns=before[0],after_ns=after[0],duration_ms=(after[0]-before[0])/1e6,submitted=before[10],returned=before[11],cached=before[12],after_submitted=after[10],after_returned=after[11],result_nonzero=bool(result),calls=calls,valid=active[9],engine=active[10],bank=active[11],slots=[bool(y) for y in active[4:8]],context_id=fst[4],context_channel=fst[5],context_ring=fst[6]))
out['timeouts']=timeouts
h,r=read('reset',0x31525047,384,8)
v=get(r[0],0,'10I2Q')
assert v[0]==h[3]==get(r[0],376,'I')[0]==1
stages={}
for i,key in enumerate(['own_before','sib_before','own_after','sib_after','sib_replayed']):
    a=get(r[0],56+64*i,'4I6Q')
    stages[key]=dict(valid=a[0],bank=a[1],csb_head=a[2],flag=a[3],occupied=[bool(x) for x in a[5:9]],progress=a[9])
out['reset']=dict(own=v[1],sib=v[2],flags=hex(v[3]),did=hex(v[4]),exDid=hex(v[5]),own_resubmitted=bool(v[3]&64),sib_resubmitted=bool(v[4]&16),before=v[-2],after=v[-1],stages=stages)
out['cross']=json.loads((p/'cross.json').read_text())[0]
assert out['cross']['channel']==32 and [out['cross'][key]['lanes']['32']['target'] for key in ('before','after')]==[8,8]
a=(p/'201347.gpuRestart').read_text()
out['restart']={k:re.search('^'+k+r':\s+([^\n]+)',a,re.M)[1] for k in ['Application','Signature','Date/Time']}
out['restart']['id']=int(re.search(r'context ID\[(\d+)\]',a)[1])
assert out['restart']['id']==timeouts[1]['context_id'] and out['restart']['Application']=='eight'
out['restart']['sha256']=hashlib.sha256(a.encode()).hexdigest()
out['testloader']=(P/'soak/b01-hot00B.err').read_text().split('(')[0]
assert 'v4.30.1:eight' in out['testloader'] and not (P/'soak/b01-hot00B.bin').exists()
h,trace=read('trace',0x31535742,40,4096)
assert h[5:7]==(1,32)
records=[]
for seq in range(h[3]-4095,h[3]+1):
    t=get(trace[(seq-1)%4096],0,'IIQ6I')
    assert t[0]==t[-1]==seq
    records.append(t)
out['bcs_trace_last']=records[-1]
print(json.dumps(out,indent=2))
