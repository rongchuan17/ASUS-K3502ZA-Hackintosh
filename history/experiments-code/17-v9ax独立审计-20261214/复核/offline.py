from pathlib import Path
import sys,tempfile,json,shutil
f=Path(__file__).resolve().parent;e=f.parent/'证据';base=f.parents[1]
c,=(base/'07-增量诊断').glob('20261214-v9ax-*')
sys.path[:0]=[str(c/'deploy'),str(c/'tests')]
import test_deploy_v9ax as test,test_verify_v9ax_p201 as ver
d=test.d
if __name__=='__main__':
 test.EVIDENCE_DIR=ver.EVIDENCE_DIR=e
 ver.main()
 test.main()
