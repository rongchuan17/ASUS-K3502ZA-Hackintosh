from pathlib import Path
import hashlib
a=next(Path('..').glob('124-*/switch.py')).read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Ctx2Q4Slot3.kext',b'Ctx2Q5Slot3.kext')
assert want!=was
Path('q5.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('124-*')/'回退/").replace("W/'q4.plist'","W/'回退/config.plist'").replace("prefix='q4.'","prefix='q5.'").replace('config.q4.stage','config.q5.stage')
s+="""
q4,q4Manifest,q3config,q3back,was=target,expect,was,back,want
target=find('129-*/候选/q5/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='e01d1eed1721f2bfbec6994a4aacf2de1cc810f05660cbbba8923570fd8e45e0'
back='config.before-q5-20261216.plist'
want=read(W/'q5.plist','HASH')
need(was.count(q4.name.encode())==1 and was.replace(q4.name.encode(),target.name.encode())==want,'q5 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q5 diff')
def checkQ4(oc,config):
 checkQ3(oc,config)
 need((oc/q3back).read_bytes()==q3config,'Q3 backup')
 live=oc/'Kexts'/q4.name
 need(tree(live)==q4Manifest,'Q4 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('Q4','Q5').replace('Q3','Q4').replace('q4.staging','q5.staging').replace('(target,expect)]','(q4,q4Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=next(Path('..').glob('124-*/simulate.py')).read_text().replace('s.q2,s.q3)','s.q2,s.q3,s.q4)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q3back,s.q3config),")
Path('simulate.py').write_text(sim)
