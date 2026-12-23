from observed import *
assert not Path('main.spin').exists()
pid=sp.check_output(['/usr/bin/pgrep','-x','WindowServer'],text=True).strip()
assert pid.isdecimal()
cmd='/usr/sbin/spindump '+pid+' 4 1 -onlyTarget -noBinary -noFile -timeline -timestampsInCallTrees machabs'
script='do shell script "'+cmd+'" with administrator privileges with prompt "仅采集 WindowServer 性能调用栈 4 秒，核对桌面合成延迟" without altering line endings'
with open('main.spin','xb') as out,open('spin.err','xb') as err,sp.Popen(['/usr/bin/osascript','-e',script],stdout=out,stderr=err) as proc:
 sampler=None
 while proc.poll() is None:
  rows=sp.check_output(['/bin/ps','-A','-o','comm='],text=True)
  if any(l.strip().endswith('spindump') for l in rows.splitlines() if 'spindump' in l):
   active=sp.run(['/usr/bin/pgrep','-f','^/usr/sbin/spindump '+pid+' 4 1 -onlyTarget'],stdout=sp.DEVNULL)
   if active.returncode==0:
    with open('main.ws','xb') as f:sampler=sp.Popen(['./times','5'],stdout=f)
    break
  time.sleep(.12)
 if sampler:print('queues',sampler.wait(),flush=True)
 print('sample',proc.wait(),flush=True)
check('end')
