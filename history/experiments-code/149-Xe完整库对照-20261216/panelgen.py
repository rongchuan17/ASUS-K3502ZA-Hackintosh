from pathlib import Path
s=next(Path('..').glob('145-*/cool.py')).read_text()
s=s.replace(' env=dict(os.environ,V9MTL_INITFIX_LOG="1")\n',Path('env.inc').read_text()).replace("['./meter',str(mode)]","['./displaycopy']").replace('==416','==20')
s=s.replace('  temps.append(temp());print(temps[-1],flush=True)','''  procs=sp.check_output(['ps','-A','-o','pcpu=,comm='],text=True)
  load=sum(float(x.split()[0]) for x in procs.splitlines() if x.endswith('MTLCompilerService'))
  heat=temp()
  print(n,heat,load,flush=True)
  if load>=10:temps.clear();time.sleep(1);continue
  temps.append(heat)''')
Path('panel.py').write_text(s)
Path('displaycopy.m').write_text(Path('probe.m').read_text().replace('usleep(65000)','usleep(100000)'))
