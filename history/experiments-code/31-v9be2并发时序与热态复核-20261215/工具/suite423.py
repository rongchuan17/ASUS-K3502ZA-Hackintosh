from mix423 import *
def main():
 directory=out/'extras'
 directory.mkdir()
 save(directory/'initial.json',state())
 verify(16)
 clean=v.dc.clean_env
 run=sp.run
 def withlog(cmd,*args,**kwargs):
  if str(cmd[0]) in (str(v.P203_BIN),str(v.GEN4Q_BIN)):
   for i in range(30):
    if rapl()['temp']<=89:break
    time.sleep(1)
   else:raise RuntimeError('heat before extras')
  proc=run(cmd,*args,**kwargs)
  if str(cmd[0]) in (str(v.P203_BIN),str(v.GEN4Q_BIN)):
   (directory/(Path(cmd[0]).name+'.log')).write_text(proc.stdout)
   check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',proc.stdout)==['v4.23'],'version')
  return proc
 try:
  v.dc.clean_env=lambda extra=None:clean({**(extra or {}),**env('C')})
  sp.run=withlog
  extra=v.run_part_a_extra(boot)
 finally:sp.run=run;v.dc.clean_env=clean
 save(directory/'extra.json',extra)
 verify(16)
 check(extra['all_passed'],'specials')
 print('specials',extra['all_passed'],flush=True)
 save(directory/'final.json',state())
if __name__=='__main__':main()
