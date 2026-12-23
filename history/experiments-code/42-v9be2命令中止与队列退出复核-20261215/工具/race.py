from run import *
from refine import new
h.versions['428']=new
with tempfile.TemporaryDirectory(dir=r) as tmp:
 d=Path(tmp);test=d/'race.m'
 test.write_text((prev/'工具/lifecycle.m').read_text().split('#ifdef MEASURE')[0]+(t/'race.m').read_text())
 for flag in (False,True):
  output=h.run(h.compile_case(d,'428',test,checked=flag))
  print(output);(a/('race-checked.log' if flag else 'race-fast.log')).write_text(output)
