from observed import *
name=sys.argv[1]
assert name.isalnum()
check(name+'before')
pid=sp.check_output(['/usr/bin/pgrep','-x','WindowServer'],text=True).strip()
assert pid.isdecimal()
cool=0
for i in range(90):
 h=temp();print(i,h,flush=True)
 cool=cool+1 if h<=65 else 0
 if cool>=5:break
 time.sleep(1)
else:raise RuntimeError('warm')
args=['/usr/sbin/spindump',pid,'4','1','-onlyTarget','-noBinary','-noFile','-timeline','-timestampsInCallTrees','machabs']
with open(name+'.spin','xb') as out,open(name+'.err','xb') as err:
 with sp.Popen(['/usr/bin/sudo','-n']+args,stdout=out,stderr=err) as p:
  start=time.monotonic()
  while p.poll() is None:
   time.sleep(.25)
   h=temp();print(round(time.monotonic()-start,2),h,flush=True)
   if h>=90 or time.monotonic()-start>=12:
    p.terminate();break
  rc=p.wait()
  print('exit',rc,flush=True)
check(name+'after')
assert rc==0 and h<90
