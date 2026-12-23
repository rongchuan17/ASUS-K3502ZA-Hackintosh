import time,subprocess as sp
exec(open('cool.py').read().split('for n in sys.argv')[0])
for i in range(30):
 p=sp.check_output(['ps','-A','-o','pid=,pcpu=,time=,comm='],text=True)
 a=[x.split(None,3)[:3] for x in p.splitlines() if x.endswith('MTLCompilerService')]
 print(i,temp(),a,flush=True)
 time.sleep(1)
