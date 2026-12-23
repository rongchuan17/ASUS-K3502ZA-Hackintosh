from guard import *
import contextlib
for i in range(2):
 with open('audit%d.json'%i,'x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q1')
 assert not rc
 d=numbers(read('/usr/sbin/ioreg','-lw0'))
 with open('csb%d.json'%i,'x') as f:json.dump({k:v for k,v in d.items() if k.startswith(('csb-','bcs-','bcs5-','wake-epoch','perf-rb-submits-','rcs-q-','q1-bcs-'))},f,indent=2)
 if not i:__import__('time').sleep(5)
