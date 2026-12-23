from pathlib import Path
import hashlib
base=next(Path('..').glob('153-*'))
a=(base/'switch.py').read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Ctx2Q5Slot3GT1Q6Q7.kext',b'Ctx2Q5Slot3GT1Q6Q7W1.kext')
assert want!=was
Path('w1.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('153-*')/'回退/").replace("W/'q7.plist'","W/'回退/config.plist'").replace("prefix='q7.'","prefix='w1.'").replace('config.q7.stage','config.w1.stage')
s+="""
q7,q7Manifest,q6config,q6back,was=target,expect,was,back,want
target=find('160-*/候选/w1/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='e59c9a29bcd5cbe2965204690b113e901d27dc9bee6595e624dff47f6e51d8c9'
back='config.before-w1-20261216.plist'
want=read(W/'w1.plist','HASH')
need(was.count(q7.name.encode())==1 and was.replace(q7.name.encode(),target.name.encode())==want,'w1 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'w1 diff')
def checkQ7(oc,config):
 checkQ6(oc,config)
 need((oc/q6back).read_bytes()==q6config,'Q6 backup')
 live=oc/'Kexts'/q7.name
 need(tree(live)==q7Manifest,'Q7 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('Q7','W1').replace('Q6','Q7').replace('q7.staging','w1.staging').replace('(target,expect)]','(q7,q7Manifest),(target,expect)]')
Path('switch.py').write_text(s)
sim=(base/'simulate.py').read_text().replace('s.q5,s.gt1,s.q6)','s.q5,s.gt1,s.q6,s.q7)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q6back,s.q6config),")
Path('simulate.py').write_text(sim)
