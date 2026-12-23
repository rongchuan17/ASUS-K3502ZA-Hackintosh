from pathlib import Path
import difflib
def read(p):return next(Path('..').glob(p)).read_text()
s=read('121-*/候选/source/queue-candidate.m').replace('v4.37','v4.39').replace('V437_FORCE','V439_FORCE').replace('V9MTL_CROSS_TRIAL','V9MTL_V439_TRIAL')
s=s.replace('++local>limit','++local>=8').replace('if (local!=limit || !compute)', 'if (local<limit || !compute || local+compute>=16)').replace('++compute;', 'if (++compute>=16) return 0;').replace('borrow the same extra render position','exceed the trial headroom through this path')
assert 'V9MTL_V439_FORCE' in s and s.count('++compute>=16')==1
Path('候选/source/queue-candidate.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(read('67-*/候选/source/queue-candidate.m').splitlines(True),s.splitlines(True))))
s=read('121-*/工具/cross.m').replace('i<=7','i<=10').replace('j<=10','j<=18').replace('i==4&&j>0','i>=4&&i<8&&j>0&&i+j<16').replace('got==1','got==4')
Path('工具/cross.m').write_text(s)
s=read('122-*/prepare.py').split("s=next(Path('..').glob('120-")[0].replace("next(Path('..').glob('121-*/候选/source'))","Path('候选/source')")
Path('buildmeter.py').write_text(s)
s=read('141-*/meter.mm').replace('dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",','dlopen(getenv("DYLD_INSERT_LIBRARIES"),')
Path('probe.mm').write_text(s)
s=read('145-*/cool.py').replace("'./meter'","'./probe'").replace('env=dict(os.environ,V9MTL_INITFIX_LOG="1")','''env=dict(os.environ,V9MTL_INITFIX_LOG="1",V9MTL_INITFIX_DISABLE="1",V9MTL_V439_FORCE="1",V9MTL_V439_TRIAL=str(int(n.startswith("x"))),DYLD_INSERT_LIBRARIES=str(Path('meter.dylib').resolve()))''')
s+='''
 log=Path(n+'.err').read_text()
 assert re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',log)==['v4.39']
 v,g,w,t,x=map(int,re.findall(r'CROSS (.*)',log)[0].split())
 print(n,v,g,w,t,x,flush=True)
 assert v==int(n.startswith('x')) and not t and not x and (v or not g)
'''
Path('run.py').write_text(s)
