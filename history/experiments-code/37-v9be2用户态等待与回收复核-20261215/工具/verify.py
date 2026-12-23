from build import *
from rcs import fast
import csv,statistics,itertools,tempfile,datetime,re
out={}
folders={i:next(r.parent.glob(str(i)+'-v9be2*')) for i in range(31,37)}
for i,path in folders.items():
 rows=(path/'SHA256SUMS.txt').read_text().splitlines()
 for row in rows:
  digest,name=row.split('  ',1);check(sha(path/name)==digest,name)
 out['manifest_'+str(i)]=len(rows)
check((a/'boot.txt').read_text().splitlines()[0]==(folders[34]/'证据/boot.txt').read_text().splitlines()[0],'boot')
out['same_session_as_34']=True
def tree(p):return {str(x.relative_to(p)):sha(x) for x in p.rglob('*') if x.is_file()}
check(sha(system)==sha(current/lib)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','system lib')
with tempfile.TemporaryDirectory(dir=r) as tmp:
 d=Path(tmp);shutil.copytree(prev/'source',d/'source')
 for old,p,v in [(prev,dst,'425'),(dst,fast,'426')]:
  receipt=json.loads((a/('build.json' if v=='425' else 'build426.json')).read_text())
  sp.run(['/usr/bin/patch','-s','-p1','-i',next(p.glob('*.diff'))],cwd=d,check=True)
  check(tree(d/'source')==tree(p/'source'),'diff')
  check(sha(p/'source/queue-candidate.m')==receipt['source'] and sha(old/lib)==receipt['prior'] and sha(p/lib)==receipt['candidate'] and sha(system)==receipt['system'],'receipt')
  check(exports(system)==exports(p/lib)==exports(old/lib) and len(exports(system))==19,'names')
  sp.run(['/usr/bin/codesign','--verify','--strict',p/lib],check=True)
  out['verified_'+v]=sha(p/lib)
def read(p):return (a/(p+'.log')).read_text()
for v in ('417','424','425','426'):
 z=read('lifecycle-'+v)
 check('cases=160' in z and 'split_wait_pairs=48 entered=48 timeouts=0\nPASS' in z,'lifecycle')
 good=int(v)>=425
 check(z.count('stale=0 marker=1 counted=0' if good else 'stale=1 marker=0 counted=1')==2,'marker')
 trials=[line.split(',') for line in read('fault-'+v).splitlines() if line.startswith('fault,')]
 ns=[int(line[2]) for line in trials]
 check(len(ns)==5 and all(int(line[3])==int(not good) for line in trials),'fault')
 out['synthetic_followup_ns_'+v]=[min(ns),statistics.median(ns),max(ns)]
 if good:
  check(read('lifecycle-'+('checked' if v=='425' else '426-checked')).endswith('PASS\n'),'sanitizer')
  for suffix in ('','-checked'):
   late=read('late-'+v+suffix)
   check('cancel_only=12 keep_older=12 waits=24 timeouts=0' in late and 'timeout=1 old_preserved=1 native_calls=1' in late,'late')
for v in ('426','checked'):check('plain_predicate,73728,8' in read('fault-'+v),'plain')
check('PASS 100 rounds 320 waits' in read('prior-group') and 'matrix,384' in read('prior-fixture') and 'cases=687960 changes=67228 missed=0 extra_targets=488420 duplicate=0' in read('prior-matrix'),'prior')
notify=list(csv.reader(read('prior-notify').splitlines()))
check(sorted((int(x),int(y),int(z)) for x,y,ms,z in notify)==sorted((x,y,int(x in [5,7])) for x in range(8) for y in range(12)),'notify')
out['max_expected_wakeup_ms']=max(float(ms) for x,y,ms,z in notify if z=='0')
total=0
def table(name):return list(csv.DictReader((a/name).read_text().splitlines()))
for prefix in ('','focus-','r26-','r26-focus-'):
 focus='focus' in prefix
 versions=['417','425','426'] if 'r26' in prefix else ['417','424','425']
 orders=list(itertools.permutations(versions))*(4 if focus else 2)
 raw=table(prefix+'timings.csv');summary=table(prefix+'speed.csv')
 ns=['1','2'] if focus else ['1','2','4','8']
 data={(x['threads'],x['version'],int(x['pair'])):x for x in raw}
 check(len(data)==len(raw)==144 and len(summary)==len(ns)*3,'rows')
 for n in ns:
  for i,order in enumerate(orders):
   for j,v in enumerate(order):
    p=data[n,v,i];count=int(p['count'])
    check(count==(32768 if focus else 8192) and int(p['order'])==j and int(p['p99_ns'])>=int(p['p50_ns'])>0,'order')
    total+=count
  for v in versions:
   row,=[x for x in summary if x['version']==v and x['threads']==n]
   for m in ['wall_ns','cpu_ns','p50_ns','p99_ns']:
    def vector(k):return [float(data[n,k,i][m]) for i in range(len(orders))]
    vals=vector(v);delta=[(b/x-1)*100 for x,b in zip(vals,vector(versions[-1]))]
    check(round(statistics.median(vals),2)==float(row[m]) and round(statistics.median(delta),2)==float(row[m+'_delta_pct']) and sum(y<0 for y in delta)==int(row[m+'_wins']),m)
out['benchmark_calls']=total
out['archived_log_hits']={}
for i,n in [(31,'fault-events'),(31,'reboot-events'),(34,'second'),(34,'watchdog')]:
 lines=(folders[i]/'证据'/(n+'.log')).read_text(errors='replace').splitlines()
 out['archived_log_hits'][n]=dict(lines=len(lines),matched=sum(bool(re.search('addCompletedHandler|NSInvalidArgumentException|NSInternalInconsistencyException|uncaught exception',x,re.I)) for x in lines))
rounds=table('backlog-rounds.csv')
slow=table('backlog-slow.csv')
sample=table('sample-1173.csv')
check(len(rounds)==24 and sum(int(x['valid']) for x in rounds)==69119 and sum(int(x['handoffs']) for x in rounds)==80224,'archived totals')
check(all(int(x['split'])==int(x['split_tmo'])==0 for x in rounds) and sum(int(x['pace_tmo']) for x in rounds)==1,'wait reason')
check(len(slow)==sum(int(x['slow']) for x in rounds)==4237,'slow counts')
check(len(sample)==12 and sum(int(x['inside']) for x in sample)==8 and sample[0]['idx']=='1173','case')
check(all(float(x['start'])>0 and float(x['gpuBegin'])<float(sample[0]['gpuBegin']) and x['q']!=sample[0]['q'] for x in sample[1:]),'overtaking')
for x in table('backlog-summary.csv'):
 group=[y for y in slow if (x['version'],x['queues'])==(y['version'],y['queues'])]
 front=[y for y in group if int(y['same_starts'])==int(y['older_unfinished'])==0]
 check(len(group)==int(x['slow']) and len(front)==int(x['head']) and sum(int(y['margin_peer'])>0 for y in front)==int(x['head_margin']),'groups')
out['archived_slow']=len(slow)
out['verified_local_time']=datetime.datetime.now().astimezone().isoformat()
print(json.dumps(out,indent=2))
