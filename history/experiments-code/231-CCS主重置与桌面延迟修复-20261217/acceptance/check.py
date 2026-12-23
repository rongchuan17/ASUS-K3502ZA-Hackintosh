from pathlib import Path
import struct,json
from capture import decode,KEYS,STAGE,COUNTERS
root=Path(__file__).resolve().parents[2]
old=next(root.glob('230-*/captures/20261217-223427-*'))
st,ui,gpu=KEYS
partial,full=sorted(old.glob('*-'+ui+'.bin'))[-2:]
x=decode(ui,partial.read_bytes())
assert not x['records'] and x['unpublished']==[1]
r=decode(ui,full.read_bytes())['records'][0]
assert r['index']==27 and r['nonnull'] and r['contexts'][0]==(7,209,27,27)
assert all([r[k]['valid'],r[k]['submitted'],r[k]['returned']]==[15,1953,1952] for k in ('before','after'))
print('CCS1 real timeout + incomplete record OK',r)
b=bytearray(sorted(old.glob('*-'+gpu+'.bin'))[-1].read_bytes())
rec=decode(gpu,b)['records'][0]
assert (rec['own'],rec['sib'],rec['order'],rec['snapHws'],rec['sibHws'])==(1,0,0,0x40004000,0)
print('CCS1 real reset OK',rec)
for i,name in enumerate(STAGE):
    struct.pack_into('<I',b,32+380,i)
    assert decode(gpu,b)['records'][0]['stage']==name
struct.pack_into('<I',b,12,9)
x=decode(gpu,b)
assert x['beyond_capacity']==1 and len(x['records'])==1 and x['unpublished']==list(range(2,9))
for bad in (b[:-1],b'\0'*len(b)):
    try:decode(gpu,bad)
    except ValueError:continue
    raise AssertionError
print('memory-only stages, overflow, corrupt data OK')
path=Path(__file__).parent/'captures'/'20261217-230958-447343'
for k in KEYS:assert decode(k,next(path.glob('*-'+k+'.bin')).read_bytes())['next']==0
samples=[json.loads(l) for l in (path/'counters.jsonl').read_text().splitlines()]
assert len(samples)>=2
for s in samples:
    x=s['xe']
    assert not s['errors'] and set(x)==set(COUNTERS)
    assert [x[k] for k in ('rec-on','rec-ex-on','rec-wa-reapply-on','rec-sigmask')]==[1,1,1,63]
    assert all(x[k]==0 for k in COUNTERS if k.startswith('ccs2-'))
print('CCS2 live read-only smoke OK',len(samples),len(COUNTERS))
