from pathlib import Path
import hashlib
a=next(Path('..').glob('108-*/switch.py')).read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Ctx2Q3Slot3.kext',b'Ctx2Q4Slot3.kext')
assert want!=was
Path('q4.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('108-*')/'回退/").replace("W/'q3.plist'","W/'回退/config.plist'").replace("prefix='q3.'","prefix='q4.'").replace('config.q3.stage','config.q4.stage')
s+="""
q3,q3Manifest,q2config,q2back,was=target,expect,was,back,want
target=find('123-*/候选/q4/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='0abb7e37f721816097f9073d124fcf2912dd70d5044b590f545a2737f0f3dd79'
back='config.before-q4-20261216.plist'
want=read(W/'q4.plist','HASH')
need(was.count(q3.name.encode())==1 and was.replace(q3.name.encode(),target.name.encode())==want,'q4 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q4 diff')
def checkQ3(oc,config):
 checkQ2(oc,config)
 need((oc/q2back).read_bytes()==q2config,'Q2 backup')
 live=oc/'Kexts'/q3.name
 need(tree(live)==q3Manifest,'Q3 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('Q3','Q4').replace('Q2','Q3').replace('q3.staging','q4.staging').replace('(target,expect)]','(q3,q3Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=next(Path('..').glob('108-*/simulate.py')).read_text().replace('s.slot3,s.q2)','s.slot3,s.q2,s.q3)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q2back,s.q2config),")
Path('simulate.py').write_text(sim)
