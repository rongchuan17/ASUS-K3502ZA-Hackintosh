"""Check the extent of the mapping from historical archives to the single-slot simulation."""
from pathlib import Path
import hashlib,json,struct
ev=next(Path('..').glob('230-*/evidence'))
def v(b,o,fmt):return struct.unpack_from('<'+fmt,b,o)
def field(b,o):return v(b,o,'I')[0]
def updates(old,end):
    out=[]
    while old!=end:
        old=0 if old+1>5 else old+1
        out.append(old)
        assert len(out)<=6
    return out
for n,index in [('159',25),('183',29)]:
    root=next(Path('..').glob(n+'-*'))
    original=json.loads((ev/(n+'.json')).read_text())
    def load(k):
        b=(root/(k+'.bin')).read_bytes()
        h=hashlib.sha256(b).hexdigest()
        assert h==original[k]['sha256']
        print(n,k,h)
        return b
    reset,ui,st=map(load,['gpu-reset-v1','ui-timeout-v1','timeout-stranded-diag-v1'])
    seq=field(reset,12)
    o=32+384*(seq-1)
    assert v(reset,o,'3I')==(seq,0,1) and field(reset,o+376)==seq
    before,mid,post=[v(reset,o+j,'4I6Q') for j in (120,248,312)]
    tm=v(reset,o+48,'Q')[0]
    bank=before[1];active=before[5+2*bank]
    assert before==mid and before[0]==before[3]==1 and active and sum(bool(a) for a in before[5:9])==1
    assert post[:4]==(1,1-bank,7,0) and post[4:]==before[4:]
    print('pre/replayed bank',bank,post[1],'pre/replayed CSB',before[2],post[2],'flag',before[3],post[3])
    histories=[]
    for j in range(field(st,12)):
        r=v(st,64+80*j,'Q18I')
        if r[1]!=index or r[0]<tm:continue
        assert r[6:11]==(1,1,0,0,1) and r[-4]==r[-3] and r[-2:]==(0,9)
        histories.append(r)
    assert len(histories)==(1 if n=='159' else 2)
    for j,r in enumerate(histories):
        slot=(r[-4]-1)%512
        print('later stranded',index,'real/target',r[4],r[3],'head=tail',r[-4],'bank',r[5],
              'one-switch bank prediction',bank,'matches',r[5]==bank,'dt_ms',round((r[0]-tm)/1e6,3))
        assert (r[5]==bank)==(n=='183' and j==0)
        assert active % 0x4000==slot*32
    print('EL0 modulo 16KiB',hex(active%16384),'candidate slot index',slot,
          'if 4KiB aligned only, candidates',[k for k in range(512) if k*32%4096==active%4096])
    print('CSB hypothetical next write at slot 0: stale software cursor visits',updates(before[2],0),'after reset visits',updates(7,0))
    for j in range(field(ui,12)):
        k=32+352*j
        if field(ui,k+4)!=index:continue
        assert field(ui,k)==field(ui,k+348)==j+1
        pr=field(ui,k+164); calls=field(ui,k+344)
        print('native progress code',pr,'active calls',calls)
        if calls:
            assert n=='183' and pr==1 and field(ui,k+240)==3 and v(ui,k+176,'Q')[0]==before[4]
            assert not any(v(ui,k+200,'4Q'))
            print('same streamer empty, bank',field(ui,k+248),'progress delta',v(ui,k+232,'Q')[0]-post[-1])
            assert field(ui,k+248)==bank and v(ui,k+232,'Q')[0]-post[-1]==1
        else:assert pr==2
    print()
report=next(Path('/Library/Logs/DiagnosticReports').glob('Kernel_2026-12-17-212427_*.gpuRestart'))
raw=report.read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
suffix=b'\nSystem Profile:\n'
folder=report.parent
saved=json.loads((ev/'reports.json').read_text())
earlier={folder/r['file']:r['sha256'] for r in saved}
last=next(folder.glob('Kernel_2026-12-17-223825*gpuRestart'))
earlier[last]=sha(next((ev.parent/'captures').glob('*/223825.gpuRestart')).read_bytes())
watch=next(folder.glob('WindowServer_2026-12-17-213655*spin'))
earlier[watch]=(ev/'stack.log').read_text().splitlines()[2].split()[-1]
matched=0;extended=0
for f,expected in earlier.items():
    data=f.read_bytes()
    if sha(data)==expected:matched+=1;continue
    split=data.rfind(suffix)
    assert split>0 and sha(data[:split])==expected
    print(f.name.split('_')[1],'original length',split,'original SHA256',expected,'appended profile bytes',len(data)-split,'current digest',sha(data))
    extended+=1
print('identical',matched,'verified exact original plus System Profile',extended)
assert matched+extended==15
parser=ev.parent/'tools/reports.py'
assert sha(parser.read_bytes())=='7f5ad1d9192cd9ad0e0cc7166165e969ba8a847e63f31300995d132540285292'
# Run the original read-only parsing part only. The historical script then
# expects 13 files and writes outputs. Neither step applies in this directory.
part=parser.read_text().split('assert len(rows)')[0]
(Path('tmp')/'inspect_reports.py').write_text(part)
import runpy
now={r['file']:r for r in json.loads(json.dumps(runpy.run_path('tmp/inspect_reports.py')['details']))}
for r in saved:
    b=now[r['file']]
    assert len(b['stamps'])==64 and b.keys()==r.keys()
    assert all(b[k]==r[k] for k in r if k!='sha256')
print('PASS 13 original reports, extracted fields identical excluding whole-file hash, 832 stamp pairs')
ccs=raw.decode().split('-- CCS Ring --',1)[1].split('-- BCS Ring --',1)[0]
assert ccs.count('= 0x00000000')>=4 and '0x000002a5   0x00000296' in raw.decode()
print('21:24:27 CCS registers zero in report, index 31 gap 15; NO software EL0 identity in that register block.')
