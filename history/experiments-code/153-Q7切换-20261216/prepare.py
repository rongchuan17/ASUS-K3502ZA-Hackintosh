from pathlib import Path
import hashlib
base=next(Path('..').glob('143-*'))
a=(base/'switch.py').read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Ctx2Q5Slot3GT1Q6.kext',b'Ctx2Q5Slot3GT1Q6Q7.kext')
assert want!=was
Path('q7.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('143-*')/'回退/").replace("W/'q6.plist'","W/'回退/config.plist'").replace("prefix='q6.'","prefix='q7.'").replace('config.q6.stage','config.q7.stage')
s+="""
q6,q6Manifest,gt1config,gt1back,was=target,expect,was,back,want
target=find('152-*/候选/q7/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='7633dbada7a1b532c645332ed7a8ef7c3b20dc1332720907f9640e5d1594e189'
back='config.before-q7-20261216.plist'
want=read(W/'q7.plist','HASH')
need(was.count(q6.name.encode())==1 and was.replace(q6.name.encode(),target.name.encode())==want,'q7 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q7 diff')
def checkQ6(oc,config):
 checkGT1(oc,config)
 need((oc/gt1back).read_bytes()==gt1config,'GT1 backup')
 live=oc/'Kexts'/q6.name
 need(tree(live)==q6Manifest,'Q6 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('Q6','Q7').replace('GT1','Q6').replace('q6.staging','q7.staging').replace('(target,expect)]','(q6,q6Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=(base/'simulate.py').read_text().replace('s.q5,s.gt1)','s.q5,s.gt1,s.q6)').replace("('config.plist',s.was),","('config.plist',s.was),(s.gt1back,s.gt1config),")
Path('simulate.py').write_text(sim)
