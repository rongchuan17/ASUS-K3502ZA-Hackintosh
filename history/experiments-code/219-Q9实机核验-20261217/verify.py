from health import check
from pathlib import Path
import csv,collections,q9,statistics
a,b,c,d,f,g=[check(p+'.json') for p in ['boot/health','natural-before','natural-after','now','burst-before','burst-after']]
assert all(x['q9']['issued']<=y['q9']['issued'] for x,y in zip([a,b,c,d,f],[b,c,d,f,g]))
for x,y in [(a,g),(b,c),(f,g)]:
 diff={k:y['counters'][k]-x['counters'][k] for k in x['counters'] if k.startswith(('q1-selected','perf-rb-submits-','q1-busyentry','q1-peerqueued','csb-','bcs5-'))}
 print('delta', {k:v for k,v in diff.items() if v})
 assert not any(v for k,v in diff.items() if k.startswith(('csb-','bcs5-')))
def meta(name):
 rows=[l.split() for l in open(name+'.log') if l.startswith('POWER ')]
 if rows:print(name,'temperature min,median,max',*[op([int(r[3]) for r in rows]) for op in (min,statistics.median,max)])
meta('natural');meta('burst')
t=list(csv.DictReader(open('natural-block.csv')))
assert len(set(v['seq'] for v in t))==len(t)
long=[v for v in t if float(v['wait_us'])>=4000]
print('over4',len(long),'overlap',collections.Counter(v['prev'] for v in long if float(v['overlap_us'])>=.9*float(v['wait_us'])))
assert len(t)==680 and len(long)==20
assert {int(v['seq']) for v in t if float(v['wait_us'])>17000}=={58659,58661}
for v in long:
 if float(v['wait_us'])>17000:assert v['q8']=='1' and v['ccs']=='0' and v['prev10depth']=='4'
pairs=[(Path(f'boot/{i}a.bin').read_bytes(),Path(f'boot/{i}b.bin').read_bytes()) for i in range(4)]
e=q9.merge(pairs)
assert len(e)==8376 and len(q9.batches(e))==3698
assert collections.Counter((s.ch,w.arg) for s,p,w,u in q9.edges(e))=={(32,10):324}
