from pathlib import Path
import subprocess as sp,tempfile,json
r=Path(__file__).resolve().parents[1]
k=r/'候选/kernel-v9be2-ccs/source'
orig=next(r.parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2/source'
assert (orig/'ASUSRcsResetWa.hpp').read_bytes()==(k/'ASUSRcsResetWa.hpp').read_bytes()
with tempfile.TemporaryDirectory(dir=r) as t:
 exe=Path(t)/'halt'
 sp.run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I'+str(k),r/'工具/halt.cpp','-o',exe],check=True)
 for p in json.loads((r/'证据/correlation.json').read_text())['reports']:
  if p['signature']=='803':sp.run([exe,str(p['head']),str(p['tail']),p['ipehr']],check=True)
