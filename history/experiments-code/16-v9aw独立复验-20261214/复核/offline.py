import sys,json,subprocess as sp,tempfile
from pathlib import Path
f=Path(__file__).resolve().parent;e=f.parent/'证据'
c,=(f.parents[1]/'07-增量诊断').glob('20261213-v9aw-*')
sys.path.insert(0,str(c/'deploy'))
import test_deploy_v9aw as t
if sys.argv[1]=='sandbox':
 a=t.run_p1_01_tests();b=t.run_p2_01_tests()
 print(json.dumps(dict(deployment=a,health=b),indent=2))
else:
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp)/'pace'
  sp.run(['clang','-O1','-fsanitize=address,undefined',c/'tests/test_v413_pace_host.c','-o',p],check=True)
  sp.run([p],check=True)
 src=c/'kernel-v9aw/verify_v9aw_host.py'
 code=src.read_text().split('(ROOT / "offline-binary-audit.json").write_text')[0]
 env={'__file__':str(src),'__name__':'__main__'};exec(compile(code,str(src),'exec'),env)
 print(json.dumps(env['audit'],indent=2))
