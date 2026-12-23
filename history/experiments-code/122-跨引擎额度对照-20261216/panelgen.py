from pathlib import Path
s=Path('retry.py').read_text()
a=s.index("  with open(n+'.txt'")
b=s.index(' finally:',a)
s=s[:a]+'''  with open(n+'.panel','x') as f,open(n+'.display','x') as d,sp.Popen(['./display','C'],stdout=f,stderr=d) as panel:
   try:
    start=time.monotonic()
    def sample():
     ts.append(temp())
     if ts[-1]>=90 or time.monotonic()-start>8:raise RuntimeError('stop')
     time.sleep(.025)
    while "ready" not in Path(n+'.display').read_text():
     assert panel.poll() is None
     sample()
    with open(n+'.txt','x') as out, open(n+'.err','x') as err,sp.Popen(['./batch'],env=env,stdout=out,stderr=err) as p:
     try:
      while p.poll() is None:sample()
      assert not p.returncode and len(Path(n+'.txt').read_text().splitlines())==24,p.returncode
     finally:
      if p.poll() is None:p.terminate()
    while panel.poll() is None:sample()
    assert panel.returncode==0
   finally:
    if panel.poll() is None:panel.terminate()
'''+s[b:]
Path('panel.py').write_text(s.replace("['./batch']","['./batch24']"))
Path('batch24.mm').write_text(Path('batch.mm').read_text().replace('i<12;i++','i<24;i++'))
