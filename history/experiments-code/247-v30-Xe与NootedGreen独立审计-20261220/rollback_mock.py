"""Only the rollback function body is evaluated with an in-memory mock namespace."""
from pathlib import Path
from types import SimpleNamespace
import ast
src=next(Path(__file__).resolve().parents[1].glob('246-*/userland/deploy/deploy_userland_v410.py'))
node=next(n for n in ast.parse(src.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='rollback')
class MockFile:
    def __init__(self,v):self.v=v
    def is_file(self):return True
    def is_symlink(self):return False
def need(ok,msg):assert ok,msg
def verify(p,v):assert p.v==v
def swap(p,q):
    if p==h:raise OSError("simulated second swap failed")
    p.v,q.v=q.v,p.v
h,a,bh,ba=[MockFile(x) for x in ['4.10','6.1','4.9','6']]
scope=dict(os=SimpleNamespace(getuid=lambda:0,sync=lambda:None),need=need,verify_dylib=verify,preflight=lambda:'v410',swap_atomic=swap,LIVE_HDR=h,LIVE_AUTO=a,SYS_BACKUP_HDR=bh,SYS_BACKUP_AUTO=ba,V49_HDR_SHA='4.9',V6_AUTO_SHA='6')
exec(compile(ast.Module(body=[node],type_ignores=[]),str(src),'exec'),scope)
try:scope['rollback']()
except OSError as e:print(e)
print('mock live hdr/auto',h.v,a.v,'mock backup hdr/auto',bh.v,ba.v)
assert (h.v,a.v,bh.v,ba.v)==('4.10','6','4.9','6.1')
