from rotate import *
import tempfile
with tempfile.TemporaryDirectory(dir=r) as tmp:
 exe=Path(tmp)/'members'
 for mode,opts in [('fast',['-O2']),('checked',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
  sp.run(['/usr/bin/clang++','-std=c++17','-I',ref/'source',*opts,t/'membership.cpp','-o',exe],check=True)
  result=sp.check_output([exe],text=True,timeout=60);print(result)
  (a/('membership-'+mode+'.log')).write_text(result)
