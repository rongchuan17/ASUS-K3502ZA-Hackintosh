from point import *
from stats import stats,read
from xepm import conf,rapl,watts
r=next((e.parents[1]/'07-增量诊断').glob('20261214-v9bc-重启*'))
sys.path.insert(0,str(r))
import verify_v9bc_post_reboot as v
def health():
 m=v.sample_ioreg_v9bc()
 if any(m.get(k)!=0 for k in v.d.CRITICAL_ZERO_KEYS):raise RuntimeError('GPU health')
 if '120.00Hz' not in get('/usr/local/libexec/k3502za-refresh-agent','--status').decode():raise RuntimeError('Hz')
def mode():
 m=conf()
 return (m['epp'],m['high_pri_credits'],m['fw_grace_ms'])
base=(48,16,15)
def phase(d,tag,params,n=12):
 health()
 if mode()!=params:raise ValueError(mode())
 x=rapl();series(10,d/(tag+'.jsonl'));y=rapl()
 s=stats(read(d/(tag+'.jsonl')))
 q,log=v.dc.run_cadence_round(d,tag,'heavy',seconds=n,mode=12)
 z=rapl();health()
 if mode()!=params:raise ValueError(mode())
 (d/(tag+'.log')).write_text(log)
 out=dict(mode=params,idle=s,desktop_w=watts(x,y),loaded_w=watts(y,z),rapl=[x,y,z],metrics=q)
 (d/(tag+'.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
 print(tag,params,s['rcs'],s['tcxc'],watts(x,y),watts(y,z),q['hit_expected_pct'],q['host_lag_p99_ms'],q['pregpu_p99_ms'],q['engine_deltas']['xe-perf-rb-submits-rcs'],flush=True)
if __name__=='__main__':
 raise SystemExit('历史对照已结束。保留代码以供核查，已停用直接执行。')
 d=e/'tuning';d.mkdir()
 if mode()!=base:raise ValueError(mode())
 health()
 print('initial',conf(),flush=True)
 phase(d,'reference',base)
 tests=[('credits',(48,4,15)),('cpu',(128,16,15)),('both',(128,4,15)),('grace',(48,16,4))]
 cmd="""set -eu
s=/usr/sbin/sysctl
test "$($s -n debug.xepm.epp)" = 48
test "$($s -n debug.xepm.high_pri_credits)" = 16
test "$($s -n debug.xepm.fw_grace_ms)" = 15
restore() {
 $s -w debug.xepm.high_pri_credits=16 debug.xepm.fw_grace_ms=15
 if /usr/bin/pmset -g batt | /usr/bin/grep -q 'AC Power' && test "$($s -n debug.xepm.epp)" = 128; then
  $s -w debug.xepm.epp=48
 fi
}
trap restore EXIT
trap 'exit 1' INT TERM HUP
"""
 for tag,(ep,cr,gr) in tests:
  cmd+=f"""/usr/bin/pmset -g batt | /usr/bin/grep -q 'AC Power'
$s -w debug.xepm.epp={ep} debug.xepm.high_pri_credits={cr} debug.xepm.fw_grace_ms={gr}
for i in $(/usr/bin/jot 41);do /bin/kill -0 {os.getpid()} || exit 1; /bin/sleep 1; done
"""
 script='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges with prompt "临时对照 XE-PM 优先级配额、EPP 与唤醒保持时间，结束恢复原参数"\nend run'
 with (d/'tuner.log').open('x') as output:
  p=sp.Popen(['/usr/bin/osascript','-e',script,cmd],stdout=output,stderr=sp.STDOUT)
  for tag,params in tests+[('restored',base)]:
   t=time.monotonic()
   while mode()!=params:
    if p.poll() is not None or time.monotonic()-t>120:raise RuntimeError((p.poll(),mode(),params))
    time.sleep(.6)
   time.sleep(2)
   phase(d,tag,params)
  print('restored',p.wait(timeout=10),conf())
