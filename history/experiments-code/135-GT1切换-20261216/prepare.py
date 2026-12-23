from pathlib import Path
import hashlib
a=next(Path('..').glob('130-*/switch.py')).read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Ctx2Q5Slot3.kext',b'Ctx2Q5Slot3GT1.kext')
assert want!=was
Path('gt1.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('130-*')/'回退/").replace("W/'q5.plist'","W/'回退/config.plist'").replace("prefix='q5.'","prefix='gt1.'").replace('config.q5.stage','config.gt1.stage')
s+="""
q5,q5Manifest,q4config,q4back,was=target,expect,was,back,want
target=find('134-*/候选/gt1/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='5fc2e9b2ad44b97d9df3b4cc5da40f4e657ff055894fc5bd5cdd21e47005c41b'
back='config.before-gt1-20261216.plist'
want=read(W/'gt1.plist','HASH')
need(was.count(q5.name.encode())==1 and was.replace(q5.name.encode(),target.name.encode())==want,'gt1 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'gt1 diff')
def checkQ5(oc,config):
 checkQ4(oc,config)
 need((oc/q4back).read_bytes()==q4config,'Q4 backup')
 live=oc/'Kexts'/q5.name
 need(tree(live)==q5Manifest,'Q5 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('Q5','GT1').replace('Q4','Q5').replace('q5.staging','gt1.staging').replace('(target,expect)]','(q5,q5Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=next(Path('..').glob('130-*/simulate.py')).read_text().replace('s.q3,s.q4)','s.q3,s.q4,s.q5)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q4back,s.q4config),")
Path('simulate.py').write_text(sim)
