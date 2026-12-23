from pathlib import Path
import subprocess as sp,csv,re,datetime as dt,collections,hashlib
p=next(Path('..').glob('230-*/evidence'))
c=next(Path('..').glob('231-*/'))
other=next(Path('..').glob('232-*/'))
def digest(f):print(hashlib.sha256(f.read_bytes()).hexdigest(),f)
raw=p/'extended.log'
digest(raw);digest(p/'replay.csv')
lines=raw.read_text().splitlines()[1:]
def time(x):
    return round((dt.datetime.strptime(x[11:23],'%H:%M:%S.%f')-dt.datetime.strptime('21:24:27.681','%H:%M:%S.%f')).total_seconds()*1000)
def select(term):return [l for l in lines if term in l]
signal=select('Signaling hardware error on channel 31..')
dq=select('GPURestartDequeued stampIdx=31 ')
sk=select('GPURestartSkipped stampIdx=31 ')
df=select('GPURestartDeferred stampIdx=31 ')
rows=list(csv.reader((p/'replay.csv').open()))[1:]
assert len(signal)==145 and len(rows)==len(sk)==144 and len(dq)>=144
assert time(signal[0])==-3143 and time(dq[0])==0
print('signals / dequeues / paired skips / deferrals',len(signal),len(dq),len(sk),len(df))
handoffs=collections.Counter()
gaps=collections.Counter()
with open('evidence/events.csv','w') as out:
    w=csv.writer(out);w.writerow(['signal_ms','dequeue_ms','skip_ms','next_signal_ms','thread','waiting_index','ticks'])
    for i,(a,b,tid,_) in enumerate(rows):
        s,d,e,n=map(time,(signal[i],dq[i],sk[i],signal[i+1]))
        assert d==int(a) and e-d==int(b) and all('[0:'+tid+']' in l for l in (dq[i],sk[i]))
        r=re.search('fromWhere=2 waitingOnIdx=(\\d+)',dq[i])
        idx=int(r[1]) if r else -1
        if r:
            assert any(s<=time(x)<=d for x in df)
            handoffs[tid,idx]+=1
        ticks=max(1,(5000-(e-s)+999)//1000)
        assert 0<=n-e-1000*ticks<=3 and n-s>=5000
        assert ticks==1 or n-s-1000<5000
        gaps[ticks]+=1
        w.writerow([s,d,e,n,tid,idx,ticks])
print('timer fit',gaps,'completed cross-thread handoffs',handoffs)
assert handoffs=={('6f',31):9,('19fb6',32):2}
assert gaps=={1:1,2:143}
assert len([l for l in select('stamp 677 (gpu_stamp=662)') if '[0:6f]' in l])==9
source=c/'source'
for fn in ['ASUSUiTimeoutDiag.hpp','ASUSCcsRecovery.hpp','ASUSStrandedChannelDiag.hpp','ASUSCcsRestoreCheck.hpp','ASUSResetPendingReplay.hpp']:
    digest(source/fn)
    print('same as 232',fn,(source/fn).read_bytes()==(other/'source'/fn).read_bytes())
src=(source/'ASUSUiTimeoutDiag.hpp').read_text()
def between(a,b):return src[src.index(a):src.index(b,src.index(a))]
test=(c/'tests/ccs.cpp').read_text().split('int main(int argc')[0]
test=test.replace('/*STRUCTS*/',between('struct Stamp {','struct Buffer {')).replace('/*STAMP*/',between('static void stamp(','static void context(')).replace('/*BRIDGE*/',between('namespace Recovery =','// Single writer (owner)'))
assert 'static void *resolveTimeout(' in test and 'static void seed()' in test
Path('tmp/test.cpp').write_text(test+Path('records.cpp').read_text()+Path('model.cpp').read_text()+'\n#endif\n')
clips=[next(Path('..').glob(n+'-*/ui-timeout-v1.bin')) for n in ('159','183')]
clips+=sorted(Path('..').glob('230-*/captures/20261217-223427*/*-ui-timeout-v1.bin'))[-2:]
clips+=[next(c.glob('acceptance/captures/20261217-231034*/*-ui-timeout-v1.bin'))]
for f in clips:digest(f)
for opt,flags in [('O2',['-O2']),('san',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
    exe='tmp/test-'+opt
    cmd=['clang++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(source),*flags,'tmp/test.cpp','-o',exe]
    print(' '.join(cmd),flush=True);sp.run(cmd,check=True)
    result=sp.check_output([exe,*clips],text=True)
    print(result,end='')
    if opt=='O2':first=result
    else:assert result==first
print('PASS both results identical')
