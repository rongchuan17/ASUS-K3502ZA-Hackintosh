"""Compare event windows on the same local clock. Published counts are cumulative, not completion signals."""
from pathlib import Path
import datetime as dt,json,re,statistics,collections,sys
folder=Path(sys.argv[1])
old=next(Path(__file__).resolve().parents[2].glob('230-*/captures/20261217-223427-*'))
def sec(s):return dt.datetime.fromisoformat(s[:23]).timestamp()
def waits(p):
    records=[]
    for line in p.read_text().splitlines():
        m=re.search(r'initial wait for 1 second expired.*stamp (\d+) \(gpu_stamp=(\d+)\)',line)
        if m:records.append((line[:23],int(m[1]),int(m[2])))
    return records
def counters(p):
    return sorted([r for f in p for r in map(json.loads,f.read_text().splitlines()) if 'error' not in r['xe'] and not r.get('errors')],key=lambda r:r['at'])
prev=counters(sorted(old.parent.glob('20261217-22*/counters.jsonl')))
curr=counters([folder/'counters.jsonl'])
for tag,data,events,windows in [
 ('CCS1',prev,waits(old/'complete.log'),[('22:38:28','22:38:56'),('22:40:26','22:41:04')]),
 ('CCS2',curr,waits(folder/'gpu.log'),[('23:14:34','23:15:01'),('23:15:30','23:15:45'),('23:16:14','23:16:57')])]:
    print(tag,len(events),'unique targets',len(set(a for _,a,b in events)),'odd',sum(a%2 for _,a,b in events),'delta 1',sum(a-b==1 for _,a,b in events))
    groups=[]
    for w in events:
        if not groups or sec(w[0])-sec(groups[-1][-1][0])>5:groups.append([])
        groups[-1].append(w)
    for g in groups:
        gaps=[sec(b[0])-sec(a[0]) for a,b in zip(g,g[1:])]
        print(g[0][0],g[-1][0],len(g),'median spacing seconds',round(statistics.median(gaps),3) if gaps else None,'target',g[0][1],g[-1][1])
    for lo,hi in windows:
        z=[x for x in data if lo<=x['at'][11:19]<hi]
        dur=sec(z[-1]['at'])-sec(z[0]['at'])
        def delta(eng):return [b['xe']['perf-rb-submits-'+eng]-a['xe']['perf-rb-submits-'+eng] for a,b in zip(z,z[1:])]
        print(z[0]['at'],z[-1]['at'],'samples',len(z),'rates R C B',*[round(sum(delta(e))/dur,2) for e in ['rcs','ccs','bcs']],'CCS intervals',delta('ccs'))
        print('busy==0',sum(x['xe']['gt-busy-pct']==0 for x in z),'floor samples',collections.Counter(x['xe'].get('gt-cur-floor-mhz') for x in z))
p=json.loads((folder/'post/comparison.json').read_text())
for tag in ['CCS2-before','CCS2-after']:
    z=[a for k,a in p.items() if k.startswith(tag)]
    assert len(z)==3
    print(tag,'fps median',statistics.median(a['fps'] for a in z),'long',sum(a['longCount'] for a in z),'of',sum(a['interval']['n'] for a in z),'medians',[(a['tickToShow']['median'],a['commitToComplete']['median']) for a in z])
