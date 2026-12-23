from pathlib import Path
from datetime import datetime
import re,statistics as stat,csv
lines=Path('evidence/extended.log').read_text().splitlines()[1:]
def timestamp(s):return datetime.strptime(s[:23],'%Y-%m-%d %H:%M:%S.%f')
def tid(s):return re.search(r'kernel\[0:(\w+)\]',s)[1]
def ms(a,b):return round((timestamp(b)-timestamp(a)).total_seconds()*1000)
for end in ['21:35:21.999','21:36:59.999']:
    log=[l for l in lines if l[11:23]<=end]
    def select(s):return [l for l in log if s in l]
    dq=select('GPURestartDequeued stampIdx=31');sk=select('GPURestartSkipped stampIdx=31');no=select('no channel associated with stamp_idx 31')
    assert len(sk)==len(no) and len(dq)>=len(sk)
    pairs=list(zip(dq,sk,no))
    assert all(tid(a)==tid(b)==tid(c) and ms(a,b)>0 and 0<=ms(b,c)<5 for a,b,c in pairs)
    print(end,'signal/dequeue/skip/6f/677-662/sync_timeout',len(select('Signaling hardware error on channel 31..')),len(dq),len(sk),sum(tid(l)=='6f' for l in sk),len(select('stamp 677 (gpu_stamp=662)')),len(select('synchronize timed out')))
    print('last',sk[-1][:23])
    for k,series in [('block',[ms(a,b) for a,b,c in pairs]),('gap',[ms(a,b) for a,b in zip(sk,dq[1:])]),('period',[ms(a,b) for a,b in zip(sk,sk[1:])])]:
        print(k,'min/median/max ms, total sec',min(series),stat.median(series),max(series),sum(series)/1000)
with open('evidence/replay.csv','w') as f:
    w=csv.writer(f); w.writerow(('start_ms_after_rcs_end','duration_ms','thread','skip'))
    for a,b,c in pairs:w.writerow([ms(select('GPURestartEnd stampIdx=1 ')[0],a),ms(a,b),tid(a),b[11:23]])
