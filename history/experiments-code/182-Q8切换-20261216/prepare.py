from pathlib import Path
import hashlib
base=next(Path('..').glob('161-*'))
a=(base/'switch.py').read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Q6Q7W1.kext',b'Q6Q7W1Q8.kext')
assert want!=was
Path('q8.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('161-*')/'回退/").replace("W/'w1.plist'","W/'回退/config.plist'").replace("prefix='w1.'","prefix='q8.'").replace('config.w1.stage','config.q8.stage')
s+="""
w1,w1Manifest,q7config,q7back,was=target,expect,was,back,want
target=find('181-*/候选/q8/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='47cf8aeb8b51a6c29d7d34640ef8b8b2253fd723ade150bbc412d67685c7b878'
back='config.before-q8-20261216.plist'
want=read(W/'q8.plist','HASH')
need(was.count(w1.name.encode())==1 and was.replace(w1.name.encode(),target.name.encode())==want,'q8 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q8 diff')
def checkW1(oc,config):
 checkQ7(oc,config)
 need((oc/q7back).read_bytes()==q7config,'Q7 backup')
 live=oc/'Kexts'/w1.name
 need(tree(live)==w1Manifest,'W1 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('W1','Q8').replace('Q7','W1').replace('w1.staging','q8.staging').replace('(target,expect)]','(w1,w1Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=(base/'simulate.py').read_text().replace('s.q6,s.q7)','s.q6,s.q7,s.w1)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q7back,s.q7config),")
Path('simulate.py').write_text(sim)
