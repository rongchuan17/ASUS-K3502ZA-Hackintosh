from pathlib import Path
import sys,re,subprocess
f=Path(__file__).resolve().parent
o=f.parent
dst=o/'证据'
if len(sys.argv)==1:
 for sub in ['kernel-v9bc/verify_v9bc_host.py','deploy/test_deploy_v9bc.py']:
  p=next((o.parent/'07-增量诊断').glob('20261214-v9bc-审计*'))/sub
  with (dst/(p.stem+'.log')).open('w') as log:
   r=subprocess.run([sys.executable,'-B',__file__,str(p)],stdout=log,stderr=subprocess.STDOUT)
  print(p.name,r.returncode,flush=True)
else:
 p=Path(sys.argv[1])
 source=p.read_text()
 source,n=re.subn(r'^(EVIDENCE_DIR|OUT_DIR|evidence_dir) = .*$',r'\1 = evidence_target',source,flags=re.M)
 if "out_dir = V9BC_DIR" in source:
  source,n=re.subn(r"^    out_dir = V9BC_DIR.*$","    out_dir = evidence_target",source,flags=re.M)
 if 'OUT_JSON = WORK' in source:
  source,n=re.subn(r'^OUT_JSON = WORK.*$',"OUT_JSON = dst / 'strict_tests.json'",source,flags=re.M)
 assert n==1
 source=source.replace('(ROOT / "offline-binary-audit.json").write_text','(dst / "offline-binary-audit.json").write_text')
 exec(compile(source,str(p),'exec'),dict(evidence_target=dst,dst=dst,__name__='__main__',__file__=str(p)))
