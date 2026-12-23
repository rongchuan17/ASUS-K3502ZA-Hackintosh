from pathlib import Path
import hashlib
a=next(Path('..').glob('135-*/switch.py')).read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Ctx2Q5Slot3GT1.kext',b'Ctx2Q5Slot3GT1Q6.kext')
assert want!=was
Path('q6.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('135-*')/'回退/").replace("W/'gt1.plist'","W/'回退/config.plist'").replace("prefix='gt1.'","prefix='q6.'").replace('config.gt1.stage','config.q6.stage')
s+="""
gt1,gt1Manifest,q5config,q5back,was=target,expect,was,back,want
target=find('142-*/候选/q6/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='87ee6c297e598ea0099bd2e9c7d614dc4907648affe815fc63ff688e101e0623'
back='config.before-q6-20261216.plist'
want=read(W/'q6.plist','HASH')
need(was.count(gt1.name.encode())==1 and was.replace(gt1.name.encode(),target.name.encode())==want,'q6 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q6 diff')
def checkGT1(oc,config):
 checkQ5(oc,config)
 need((oc/q5back).read_bytes()==q5config,'Q5 backup')
 live=oc/'Kexts'/gt1.name
 need(tree(live)==gt1Manifest,'GT1 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('GT1','Q6').replace('Q5','GT1').replace('gt1.staging','q6.staging').replace('(target,expect)]','(gt1,gt1Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=next(Path('..').glob('135-*/simulate.py')).read_text().replace('s.q4,s.q5)','s.q4,s.q5,s.gt1)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q5back,s.q5config),")
Path('simulate.py').write_text(sim)
