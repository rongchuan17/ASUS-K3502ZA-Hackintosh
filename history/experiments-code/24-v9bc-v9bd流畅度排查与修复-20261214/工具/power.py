from point import *
import threading
key=sys.argv[1] if len(sys.argv)>1 else 'visible'
if not key.isalnum():raise ValueError(key)
out=e/(key+'.power.txt')
if out.exists():raise ValueError('duplicate')
cmd='/usr/bin/powermetrics --samplers cpu_power,gpu_power,thermal -i 2000 -n 8'
def power():
 p=sp.run(['/usr/bin/osascript','-e','do shell script "'+cmd+'" with administrator privileges with prompt "只读采集 16 秒 CPU/GPU 频率、封装功率与温控状态"'],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=120)
 out.write_text(p.stdout)
 print(p.returncode,flush=True)
t=threading.Thread(target=power);t.start()
with (e/(key+'.jsonl')).open('x') as h:
 while t.is_alive():
  print(json.dumps(sample()),file=h,flush=True)
  time.sleep(1)
 t.join()
