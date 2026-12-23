from credits import guard,sp
src=guard(1234,5678)
assert src.count('/usr/sbin/sysctl')==3
for name,start,live,tick,ret,expect in [
 ('expire',16,'true',':',0,'32 16'),
 ('release',16,'test "$x" != 32',':',0,'32 16'),
 ('error',16,'true','exit 7',7,'32 16'),
 ('baseline-mismatch',24,'true',':',4,''),
 ('gone',16,'false',':',3,''),
 ('user-change',16,'true','x=21;break',1,'32')]:
 s='x='+str(start)+'\n'+src.replace('/usr/sbin/sysctl -n debug.xepm.high_pri_credits','echo "$x"').replace('/bin/kill -0 1234 && /bin/kill -0 5678',live).replace('/bin/sleep 1',tick)
 for val in ['16','32']:
  s=s.replace('/usr/sbin/sysctl -w debug.xepm.high_pri_credits='+val,'x='+val+'; echo "$x"')
 assert '/usr/sbin/sysctl' not in s and '/bin/kill' not in s
 p=sp.run(['/bin/sh','-c',s],text=True,capture_output=True,timeout=3)
 print(name,p.returncode,p.stdout.split())
 assert p.returncode==ret and ' '.join(p.stdout.split())==expect
