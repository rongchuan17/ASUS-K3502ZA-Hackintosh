from pathlib import Path
import hashlib
base=next(Path('..').glob('200-*'))
a=(base/'switch.py').read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Q6Q7W1Q8W2.kext',b'Q6Q7W1Q8W2Q9.kext')
assert want!=was and hashlib.sha256(was).hexdigest()=='d690f7ab0f2503cc778e5ec74a964d217fc728861bce76e302d89c0327661fc3'
Path('q9.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('200-*')/'回退/").replace("W/'w2.plist'","W/'回退/config.plist'").replace("prefix='w2.'","prefix='q9.'").replace('config.w2.stage','config.q9.stage')
s+="""
w2,w2Manifest,q8config,q8back,was=target,expect,was,back,want
target=find('217-*/候选/q9/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='f244565900869d400af937ab34ab19c994328c68c9f9af5720a7076972b851ef'
back='config.before-q9-20261217.plist'
want=read(W/'q9.plist','HASH')
need(was.count(w2.name.encode())==1 and was.replace(w2.name.encode(),target.name.encode())==want,'q9 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d and entry['Enabled'],'q9 diff')
def checkW2(oc,config):
 checkQ8(oc,config)
 need((oc/q8back).read_bytes()==q8config,'Q8 backup')
 live=oc/'Kexts'/w2.name
 need(tree(live)==w2Manifest,'W2 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('W2','Q9').replace('Q8','W2').replace('w2.staging','q9.staging').replace('(target,expect)]','(w2,w2Manifest),(target,expect)]').replace("W/'回退'/q8.name)==q8Manifest","W/'回退'/w2.name)==w2Manifest")
Path('switch.py').write_text(s)
sim=(base/'simulate.py').read_text().replace('s.w1,s.q8)','s.w1,s.q8,s.w2)').replace("('config.plist',s.was),","('config.plist',s.was),(s.q8back,s.q8config),")
Path('simulate.py').write_text(sim)
