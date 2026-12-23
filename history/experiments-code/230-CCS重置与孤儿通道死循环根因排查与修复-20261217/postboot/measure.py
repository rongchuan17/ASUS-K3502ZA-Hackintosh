from pathlib import Path
import sys,json,re,datetime,subprocess
folder=Path(__file__).resolve().parent
d=folder.parents[1]
sys.path.insert(0,str(next(d.glob('224-*'))))
import analyze
results={}
for tag,f in [('v26',next(d.glob('229-*/benchmarks/v26_live_present_120hz_frames.txt')))]+[(i,folder/('frames'+str(i if i>1 else '')+'.txt')) for i in (1,2,3,4)]:
 rows=[analyze.Row(*map(float,l.split())) for l in f.read_text().splitlines()]
 assert len(rows)==480 and all(r.state==4 for r in rows)
 bad=[int(r.idx) for r in rows if r.shown<=0]
 s=analyze.measure(rows[60:],120.0)
 print(tag,s['fps'],s['interval'],s['longCount'],s['over25'],'zeroShown',bad)
 results[tag]=dict(zeroShown=bad,**s)
(folder/'comparison-four.json').write_text(json.dumps(results,indent=2))
io=subprocess.check_output(['/usr/sbin/ioreg','-lw0'],text=True,errors='replace')
keys='rec-resets gpu-reset-diag-count wake-timeout-count stranded-null-timeouts stranded-work-count ccs-timeout-repeated-mask ccs-timeout-seen-mask perf-rb-submits-rcs perf-rb-submits-ccs perf-rb-submits-bcs'.split()
counters={k:int(v) for k,v in re.findall(r'"xe-([^"]+)" = (\d+)',io) if k in keys}
assert len(counters)==len(keys)
counters['time']=datetime.datetime.now().isoformat()
print(counters)
(folder/'after-four.json').write_text(json.dumps(counters,indent=2))
