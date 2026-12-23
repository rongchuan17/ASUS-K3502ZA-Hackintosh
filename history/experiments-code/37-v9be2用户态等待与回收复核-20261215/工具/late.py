from regression import *
with tempfile.TemporaryDirectory(dir=r) as tmp:
 d=Path(tmp)
 (d/'late.m').write_text((t/'late.m').read_text().replace('#include "lifecycle.m"',(t/'lifecycle.m').read_text()))
 for v in ('425','426'):
  for enabled in (False,True):
   save('late-'+v+('-checked' if enabled else ''),run(compile_case(d,v,d/'late.m',checked=enabled)))
