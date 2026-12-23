import subprocess as sp,sys
exec(open('cool.py').read().split('for n in sys.argv')[0])
for i in range(45):
 p=sp.check_output(['ps','-A','-o','pcpu=,comm='],text=True)
 load=sum(float(x.split()[0]) for x in p.splitlines() if x.endswith('MTLCompilerService'))
 heat=temp()
 print(i,heat,load,flush=True)
 if i==0:count=0
 count=count+1 if heat<=67 and load<10 else 0
 if count>=4:break
 time.sleep(1)
else:raise RuntimeError('background')
sp.run([sys.executable,'-B','rotate.py',*sys.argv[1:]],check=True)
