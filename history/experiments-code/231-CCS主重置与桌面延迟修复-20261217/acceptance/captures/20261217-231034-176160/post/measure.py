from pathlib import Path
import sys,json,math
p=Path(__file__).resolve().parent
d=p.parents[4]
sys.path.insert(0,str(next(d.glob('224-*'))))
import analyze
results={}
samples=[('v26',next(d.glob('229-*/benchmarks/v26_live_present_120hz_frames.txt')))]
for version,folder in [('CCS1',next(d.glob('230-*/postboot'))),('CCS2-before',next(d.glob('231-*/postboot/20261217-230736-*'))),('CCS2-after',p)]:
 for i,f in enumerate(sorted(folder.glob('frames*.txt')),1):
  samples.append((version+'-'+str(i),f))
for tag,f in samples:
 meta={a[0]:a[1:] for a in map(str.split,f.with_name(f.name.replace('frames','meta')).read_text().splitlines()) if a}
 assert meta['begin']==meta['end'] and abs(float(meta['begin'][-1])-120)<.1
 assert meta['profile'][0]=='scroll' and abs(float(meta['profile'][1])-120)<.1
 assert meta['profile'][2:]==['672','384','480']
 n,ticks,skips,done,seen,fail,visible=map(int,meta['result'])
 assert n==done==seen==480 and not fail and visible==1
 rows=[analyze.Row(*map(float,l.split())) for l in f.read_text().splitlines()]
 assert len(rows)==480 and all(r.idx==i and r.state==4 and all(map(math.isfinite,r)) for i,r in enumerate(rows))
 bad=[int(r.idx) for r in rows if r.shown<=0]
 s=analyze.measure(rows[60:],120.0)
 print(tag,s['fps'],s['interval'],s['longCount'],s['over25'],s['tickToShow']['median'],s['commitToComplete']['median'],'zeroShown',bad)
 results[tag]=dict(zeroShown=bad,meta=meta,**s)
print('sources',len(results))
(p/'comparison.json').write_text(json.dumps(results,indent=2))
