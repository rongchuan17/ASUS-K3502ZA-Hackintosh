"""One bounded trial of the user's approved 16 -> 32 -> 16 RCS scheduling change.
No system installation. Privileged shell executes only literal system utilities.
"""
import os
from base import *
import screen
from contextlib import contextmanager
def get():
 return int(sp.check_output(['/usr/sbin/sysctl','-n','debug.xepm.high_pri_credits']))
def guard(owner,lease):
 check(type(owner)==int and owner>1 and type(lease)==int and lease>1,'pid')
 return '''set -eu
read_credit() { /usr/sbin/sysctl -n debug.xepm.high_pri_credits; }
alive() { /bin/kill -0 OWNER && /bin/kill -0 LEASE; }
restore() {
    if test "$(read_credit)" = 32 ; then
        /usr/sbin/sysctl -w debug.xepm.high_pri_credits=16
    fi
    test "$(read_credit)" = 16
}
alive || exit 3
test "$(read_credit)" = 16 || exit 4
trap restore EXIT
trap 'exit 5' INT HUP TERM
/usr/sbin/sysctl -w debug.xepm.high_pri_credits=32
test "$(read_credit)" = 32 || exit 6
i=0
while test "$i" -lt 85 && alive ; do
    /bin/sleep 1
    i=$((i+1))
done
'''.replace('OWNER',str(owner)).replace('LEASE',str(lease))
@contextmanager
def temporary(d):
 check(get()==16,'baseline')
 lease=sp.Popen(['/bin/sleep','240'])
 cmd=guard(os.getpid(),lease.pid)
 applescript='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges with prompt "临时测试 GPU 高优先级调度配额 16 到 32，最多 85 秒后自动恢复 16，不改 EFI"\nend run'
 (d/'guard.sh.txt').write_text(cmd)
 admin=None
 try:
  admin=sp.Popen(['/usr/bin/osascript','-e',applescript,cmd],stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
  start=time.monotonic()
  while get()!=32:
   check(admin.poll() is None and time.monotonic()-start<130,'authorization unavailable')
   time.sleep(.4)
  print('active',get(),flush=True)
  time.sleep(2)
  verify(32)
  yield
 finally:
  if lease.poll() is None:lease.terminate()
  lease.wait(timeout=4)
  if admin is not None:
   data=admin.communicate(timeout=95)[0]
   (d/'guard.log').write_text(data)
  check(get()==16,'restore')
  print('restored',get(),flush=True)
  save(d/'restored.json',verify(16))
def run(d,tag,credits):
 old=screen.verify
 try:
  screen.verify=lambda expected:verify(credits)
  r=screen.one(d/tag,'A')
 finally:screen.verify=old
 vals=[x['high_pri_credits'] for x in readmeter.read(d/tag/'samples.jsonl')]
 check(len(vals)==31 and set(vals)=={credits},'sampled setting')
 r['credits']=credits
 return r
def main():
 d=out/'credits';d.mkdir()
 save(d/'before.json',state())
 results=[]
 try:
  results.append(run(d,'1-base',16))
  with temporary(d):
   results.append(run(d,'2-test',32))
   results.append(run(d,'3-test',32))
  time.sleep(2)
  results.append(run(d,'4-base',16))
  table(d/'results.csv',results)
 finally:
  save(d/'after.json',state())
  check(get()==16,'final')
if __name__=='__main__':main()
