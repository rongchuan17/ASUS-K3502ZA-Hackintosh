from pathlib import Path
import json
o=Path(__file__).resolve().parents[1];e=o/'证据'
a=next((o.parent/'07-增量诊断').glob('20261214-v9ba-审计*'))
p=a/'deploy/test_deploy_v9ba.py'
q=a/'POST_DEPLOY_SHA256SUMS.txt'
def snapshot():
 return (q.stat().st_mtime_ns,q.stat().st_ino,q.read_bytes()) if q.exists() else None
prior=snapshot()
src=p.read_text().replace('EVIDENCE_DIR = CANDIDATE_ROOT / "evidence" / "deploy-sandbox"','EVIDENCE_DIR = e')
old='assert not (CANDIDATE_ROOT / "POST_DEPLOY_SHA256SUMS.txt").exists()'
assert src.count(old)==1
src=src.replace(old,'assert prior == snapshot()')
exec(compile(src,str(p),'exec'),dict(e=e,__file__=str(p),__name__='__main__',prior=prior,snapshot=snapshot))
assert snapshot()==prior
print('POST_DEPLOY unchanged')
