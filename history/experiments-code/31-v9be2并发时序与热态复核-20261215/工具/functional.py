"""Run the existing 19-part acceptance suite with per-test thermal and identity checks."""
from context import *
import importlib.util
reg=candidate.parent/'regression.py'
check(sha(candidate)==digest,'image')
thermal_log=out/'functional-temp.jsonl'
check(not thermal_log.exists(),'exclusive run')
before=verify(16)
save(out/'functional-before.json',before)
spec=importlib.util.spec_from_file_location('suite',str(reg));suite=importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)
check(suite.V423==candidate,'library')
old=suite.run_step
def step(name,cmd,env,timeout):
 for i in range(24):
  initial=rapl()
  if initial['temp']<=89:break
  time.sleep(1)
 else:raise RuntimeError('start temp high at '+name)
 check(env['DYLD_INSERT_LIBRARIES']==str(candidate),'process')
 q=old(name,cmd,dict(env,V9MTL_INITFIX_LOG='1'),timeout=timeout)
 versions=re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',q['output'])
 final=rapl()
 with thermal_log.open('a') as fd:fd.write(json.dumps(dict(name=name,versions=versions,begin=initial['temp'],end=final['temp'],rc=q['rc']))+'\n')
 check(not set(versions)-{'v4.23'},'unexpected image')
 check(final['temp']<97,'heat')
 return q
suite.run_step=step
try:suite.main()
finally:save(out/'functional-after.json',verify(16))
