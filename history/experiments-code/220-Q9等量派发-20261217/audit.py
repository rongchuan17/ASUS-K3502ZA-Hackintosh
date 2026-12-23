from pathlib import Path
import contextlib,json,guard
def read(p):return json.loads(Path(p).read_text())
def check(file):
 a=read("preflight.json");b=read(file)
 assert a["session"]==b["session"]==read('boot/health.json')['session']
 assert a["expectedUUID"]==b["expectedUUID"]=='470C0F62-EF88-3059-ACFB-E28CDF9CE8A9'
 for d in [a,b]:
  assert not d["issues"] and not d['w2'] and not d['rare']['faultCount'] and not d['q9']['drops']
  assert d['observations']==['decoder match only, dispatch and stamp retirement unverified']
  c=d['counters']
  assert all(not c[k] for k in ('gpu-reset-diag-count','rcs-q-no-progress','slot1-changed','ctx1-init-invalid','ctx1-slot-invalid'))
  v={k[5:]:x for k,x in c.items() if k.startswith('bcs5-')}
  assert v['count']==v['stable']==v['confirmed']==1 and v['first-reason']==5
  assert all(v['first-'+k]==5 for k in ('slot','entry','before','after'))
  assert [v['first-'+k] for k in ('incoming','lo','hi','lastLo','lastHi','nativeType','nativeId','refreshed','polls')]==[6,0x3ff8018,12<<15,0x3ff8018,6<<15,24,6,1,0]
 assert all(b["counters"][k]==v for k,v in a["counters"].items() if k.startswith(('csb-','bcs5-')) or 'timeout' in k)
 assert b['q9']['issued']>=a['q9']['issued']
 print(file,b['time'],b['q9']['issued'],[b['counters']['perf-rb-submits-'+k] for k in ['rcs','ccs','bcs']],flush=True)
 return b
def snap(file):
 with open(file,'x') as f,contextlib.redirect_stdout(f):
  rc=guard.main('bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2-q9')
 assert rc==0
 return check(file)
if __name__=='__main__':
 import sys
 for f in sys.argv[1:]:check(f)
