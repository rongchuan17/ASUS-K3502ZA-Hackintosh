from mix423 import *
from screen import child,ExitStack
from measure import checkmode
import difflib
src=next(root.parent.glob('27-v9be呈现时序*'))/'工具'
def build():
 orig=(src/'trace.m').read_text()
 s=orig
 def sub(a,b):
  nonlocal s
  check(s.count(a)==1,a);s=s.replace(a,b)
 sub('int main(int argc, char **argv) {','#include "shared.inc"\nint main(int argc, char **argv) {')
 sub('if (!ps || !q) return 3;', '''if (!ps || !q) return 3;
        if(!csvPath || seconds!=12 || mode!=12)return 100;
        int prepare=prepareQueues(dev);if(prepare)return prepare;''')
 sub('            CVDisplayLinkStart(link);','''            startQueues(ps,endDeadline-seconds);
            CVDisplayLinkStart(link);''')
 sub('        [panel orderOut:nil];','''        [panel orderOut:nil];
        int saveResult=saveQueues(csvPath);if(saveResult)return saveResult;''')
 (scripts/'concurrent.m').write_text(s)
 (scripts/'concurrent.diff').write_text(''.join(difflib.unified_diff(orig.splitlines(True),s.splitlines(True),fromfile='trace.m',tofile='concurrent.m')))
 sp.run(['/usr/bin/clang','-O2','-fobjc-arc','-fblocks','-Werror',scripts/'concurrent.m','-o',scripts/'concurrent',*[a for n in ['AppKit','CoreVideo','Metal','QuartzCore','CoreGraphics','Foundation'] for a in ('-framework',n)]],check=True)
def audit(d):
 log=(d/'probe.log').read_text();tag=d.name
 version='v4.23' if tag.endswith('C') else 'v4.17'
 check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[version],'version')
 def fields(prefix):return v._parse_kv_metrics(next(x for x in log.splitlines() if x.startswith(prefix)))
 m=fields('CADENCE_V7');q=fields('SHARED')
 check(m['mode']==12 and m['sec']==12 and m['expected_60hz']==720 and m['max_fps']==120 and m['buffers']==3 and m['max_inflight']==1,'mode')
 bg=rows(d/'frames.csv.bg');fg=rows(d/'frames.csv')
 check(len(bg)==1920 and len(fg)==m['submitted'] and q['handoffs']==len(bg)+len(fg),'workload')
 check(all(x['status']==4 and x['start']>0 and min(x['finish'],x['returned'])>=x['start'] for x in bg),'completion')
 check(len({(x['queue'],x['group'],x['index']) for x in bg})==1920,'identity')
 check(not m['cb_errs'] and not any(q[k] for k in ('errors','active','pending','oom','split_tmo')),'errors')
 shown=[x for x in fg if x['presented_t']>0]
 delays=[(y['presented_t']-x['presented_t'])*1000 for x,y in zip(shown,shown[1:])]
 hits=sum(abs(x-1000/60)<=2.2 for x in delays)
 check(hits==m['hit_2x'] and sum(x<=0 for x in delays)==m['non_pos_intervals'] and len(shown)==m['shown'],'display')
 test=lambda t:m['wall']<=t<m['wall']+12
 focus=[x.split()[1] for x in (d/'focus.log').read_text().splitlines() if test(float(x.split()[0]))]
 meter=readmeter.report([x for x in readmeter.read(d/'meter.jsonl') if test(x['wall'])])
 sizes=sorted({(x['width'],x['height']) for x in meter['window'] if x.get('width')})
 check(meter['health'] and not meter['sched']['rcs_el1_seen'] and meter['temp'][2]<97,'health')
 check(len(focus)>=10 and len(sizes)>=1,'window')
 goal='chat' if tag[0]=='f' else 'other'
 valid=not m['non_pos_intervals'] and len(sizes)==1 and focus.count(goal)==len(focus) and not q['tmo']
 pct99=lambda a,b:pct([1000*(x[b]-x[a]) for x in bg],.99)
 ticks=rows(d/'frames.csv.ticks')
 ft=[x for x in ticks if x['submitted'] and x['shown']>0]
 check(len(ft)==len(shown),'shown')
 lag=[x for x in ft if x['shown']-x['tick']>.045]
 pre=sum(0<x['completed']<=x['requested'] for x in lag)
 r=dict(tag=tag,version=version,valid=valid,chat=focus.count('chat'),other=focus.count('other'),sizes=sizes,hit=m['hit_expected_pct'],valid_hit=m['hit_valid_pct'],p50=m['host_lag_p50_ms'],p99=m['host_lag_p99_ms'],nonpos=m['non_pos_intervals'],queue99=m['pregpu_p99_ms'],miss=len(lag),ready=pre,waits=q['waits'],timeouts=q['tmo'],cb=q['handoffs'],bg99=pct99('start','finish'),commit99=pct99('start','returned'),late_start=pct99('due','start'),rcs=meter['rcs'],pkg=meter['pkg'],peak=meter['temp'][2])
 r['passed']=valid and min(r['hit'],r['valid_hit'])>=95 and r['p50']<=32 and r['p99']<=45
 return r
def one(d):
 d.mkdir()
 checkmode(0)
 save(d/'before.json',verify(16))
 for _ in range(30):
  if rapl()['temp']<=88:break
  time.sleep(1)
 else:raise RuntimeError('too hot')
 with ExitStack() as stack:
  meter=stack.enter_context(child([f/'meter','16'],d/'meter.jsonl',{}))
  focus=stack.enter_context(child([f/'focus','16'],d/'focus.log',{}))
  time.sleep(.3)
  p=stack.enter_context(child([scripts/'concurrent','--mode','12','--buffers','3','--max-inflight','1','--dl-latency','1.00','--slack-periods','2.00','--seconds','12','--min-dur-mult','1.200','--settle-sec','.400','--csv',d/'frames.csv'],d/'probe.log',env(d.name[-1])))
  check(p.wait(timeout=23)==0,'probe')
  check(meter.wait(timeout=8)==focus.wait(timeout=5)==0,'coverage')
 save(d/'after.json',verify(16))
 r=audit(d)
 save(d/'check.json',r);print(*r.values(),flush=True)
 return r
def series(target,order):
 d=out/'shared';d.mkdir(exist_ok=True)
 records=[]
 for i,arm in enumerate(order):records.append(one(d/(target+str(i+1)+arm)));table(d/(target+'.csv'),records)
if __name__=='__main__':
 if sys.argv[1]=='build':build()
 else:
  import recovery_guard as rg
  rg.preflight(out)
 if sys.argv[1]=='front':series('f','ACCA')
 if sys.argv[1]=='other':
  stop=out/'companion.stop'
  check(not stop.exists(),'session')
  proc=sp.Popen(['/usr/bin/open','-n','-W',str(src/'DisplayCheck.app'),'--args',str(stop)])
  try:
   time.sleep(1.5);check(proc.poll() is None,'companion')
   series('o','CAAC')
  finally:
   stop.write_text('stop\n')
   print('companion exit',proc.wait(timeout=12),flush=True)
