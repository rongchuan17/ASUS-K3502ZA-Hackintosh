"""A single time-limited 32-credit pilot. Never touch the safety and single-EL switches."""
from daily import *
def main():
 s=checked()
 if s['mode']['high_pri_credits']!=16 or s['mode']['rcs_single_el']!=1 or s['thermal']['temp']>=90:raise RuntimeError('baseline or temperature')
 if (e/'credits32').exists():raise FileExistsError('credits32')
 # Fixed system commands. The privileged process has no dependency on this script to restore.
 shell="""set -eu
s=/usr/sbin/sysctl
test "$($s -n debug.xepm.high_pri_credits)" = 16
test "$($s -n debug.xepm.rcs_single_el)" = 1
restore() {
 if test "$($s -n debug.xepm.high_pri_credits)" = 32; then
   $s -w debug.xepm.high_pri_credits=16
 fi
}
trap restore EXIT
trap 'exit 1' INT TERM HUP
$s -w debug.xepm.high_pri_credits=32
/bin/sleep 100
"""
 prompt='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges with prompt "限时 100 秒测试 Xe 桌面高优先级配额 32，到时自动恢复为 16"\nend run'
 with (e/'credits32-control.log').open('x') as fp:
  proc=sp.Popen(['/usr/bin/osascript','-e',prompt,shell],stdout=fp,stderr=sp.STDOUT)
  try:
   while conf()['high_pri_credits']!=32:
    if proc.poll() is not None:raise RuntimeError('control ended')
    time.sleep(1)
   time.sleep(3)
   with (e/'credits32-focus.log').open('x') as ff:
    monitor=sp.Popen([str(f/'focus'),'90'],stdout=ff)
    try:
     time.sleep(1.3)
     if not (e/'credits32-focus.log').read_text().strip().endswith(' chat'):raise RuntimeError('not foreground')
     run('credits32',['quiet','heavy'])
    finally:
     if monitor.poll() is None:monitor.terminate()
     monitor.wait(timeout=5)
  finally:
   ret=proc.wait(timeout=111)
   after=checked()
   save(e/'credits32-restore.json',dict(before=s,after=after,rc=ret))
   if s['mode']!=after['mode']:raise RuntimeError('review restore')
   print('restored',ret,after['mode'],flush=True)
if __name__=='__main__':main()
