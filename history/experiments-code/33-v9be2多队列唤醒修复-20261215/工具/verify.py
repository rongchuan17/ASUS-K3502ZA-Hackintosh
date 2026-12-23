from pathlib import Path
import json,hashlib,subprocess as sp,csv,statistics as st,shutil,tempfile,re
r=Path(__file__).resolve().parents[1];base=next(r.parent.glob('31-v9be2并发*'))
a=r/'证据';dst=r/'候选/metal-v424'
def check(x,n):
 if not x:raise ValueError(n)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
build=json.loads((a/'build.log').read_text())
lib='libv9mtlinitfix.dylib';system=Path('/Library/GPUBundles/V9AV1')/lib
old=next((r.parent/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417'))
check(sha(system)==sha(old/lib)==build['system'],'system')
check(sha(dst/lib)==build['candidate'] and sha(base/'候选/metal-v423'/lib)==build['prior'],'candidate')
def exports(p):return set(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
check(exports(system)==exports(dst/lib) and len(exports(system))==19,'exports')
sp.run(['/usr/bin/codesign','--verify','--strict',dst/lib],check=True)
with tempfile.TemporaryDirectory(dir=r) as t:
 stage=Path(t);shutil.copytree(base/'候选/metal-v423/source',stage/'source')
 sp.run(['/usr/bin/patch','-p1','-i',dst/'v423-v424.diff'],cwd=stage,check=True)
 check({p.name:sha(p) for p in (stage/'source').glob('*')}=={p.name:sha(p) for p in (dst/'source').glob('*')},'delta')
def text(n):return (a/(n+'.txt')).read_text().splitlines()
result=dict(build=build,wait={},multi={},matrix={},fixture={})
for v in ('417','423','424'):
 rows=list(csv.reader(text('notify-'+v)))
 report={}
 for n in range(8):
  if n in (0,7) and v=='417':continue
  part=[x for x in rows if int(x[0])==n]
  values=[float(x[2]) for x in part]
  timeouts=sum(int(x[3]) for x in part)
  check(len(values)==12 and timeouts==(12 if n in (5,7) else 0),'single')
  slow=(n in (5,7)) or (n in (0,1,2,3) and v!='424')
  check((min(values)>20 if slow else max(values)<12),'release timing')
  report[n]=dict(median_ms=st.median(values),max_ms=max(values),timeouts=timeouts)
 result['wait'][v]=report
for v in ('423','424','sanitized'):
 group=text('group-'+v);rows=[list(map(int,l.split(','))) for l in group[:-1]]
 check(len(rows)==len({tuple(l[:3]) for l in rows})==100 and sum(l[3] for l in rows)==320 and group[-1].startswith('PASS'),'group')
 slow=sum(l[4]>15000 for l in rows)
 check(slow==(40 if v=='423' else 0),'late')
 result['multi'][v]=dict(max_us=max(l[4] for l in rows),over15ms=slow)
 f=text('fixture-'+v)
 check(len(f)==41 and f[-1]=='matrix,384','fixture')
 for n in range(4):
  part=[l.split(',') for l in f if l.startswith('return,%d,'%n)]
  check(len(part)==10 and all(int(x[-1])==int(n in (1,2)) for x in part),'completion')
 result['fixture'][v]='40 threads, 384 combinations'
 counts={k:int(i) for k,i in re.findall(r'(\w+)=(\d+)',text('matrix-'+v)[0])}
 check(counts['cases']==687960 and counts['changes']==67228 and counts['missed']==(10356 if v=='423' else 0),'matrix')
 result['matrix'][v]=counts
trace=list(csv.DictReader((a/'replay.csv').open()))
check(len(trace)==96 and len({(x['env'],x['tag'],x['begin'],x['early']) for x in trace})==96,'trace')
check(all(int(x['423_split'])==int(x['424_split'])==5760 for x in trace),'split')
stages=list(csv.DictReader((a/'stages.csv').open()))
check(sum(int(x['count'])+int(x['excluded']) for x in stages)==69120,'stages')
check(sum(int(x['commit_over20']) for x in stages if x['queues']=='2')==0,'slow')
(a/'verified.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS hashes, ABI exports, signature, patch replay, timing, multi-waiter, sanitizers, trace')
