from pathlib import Path
import hashlib
base=next(Path('..').glob('182-*'))
a=(base/'switch.py').read_text()
was=Path('回退/config.plist').read_bytes()
want=was.replace(b'Q6Q7W1Q8.kext',b'Q6Q7W1Q8W2.kext')
assert want!=was and hashlib.sha256(was).hexdigest()=='ab9617e61f393fe8354120339ef16db8df58bebe811aa2ab79584b2118a2bc27'
Path('w2.plist').write_bytes(want)
pos=a.index('def local():')
s=a[:pos].replace("W/'回退/","find('182-*')/'回退/").replace("W/'q8.plist'","W/'回退/config.plist'").replace("prefix='q8.'","prefix='w2.'").replace('config.q8.stage','config.w2.stage')
s+="""
q8,q8Manifest,w1config,w1back,was=target,expect,was,back,want
target=find('199-*/候选/w2/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='90c223aa21e7783fc33eeecdc0d427df90233b997737fe527fd9a016c3dfad6f'
back='config.before-w2-20261216.plist'
want=read(W/'w2.plist','HASH')
need(was.count(q8.name.encode())==1 and was.replace(q8.name.encode(),target.name.encode())==want,'w2 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'w2 diff')
def checkQ8(oc,config):
 checkW1(oc,config)
 need((oc/w1back).read_bytes()==w1config,'W1 backup')
 live=oc/'Kexts'/q8.name
 need(tree(live)==q8Manifest,'Q8 rollback');verify(live)
""".replace('HASH',hashlib.sha256(want).hexdigest())
s+=a[pos:].replace('Q8','W2').replace('W1','Q8').replace('q8.staging','w2.staging').replace('(target,expect)]','(q8,q8Manifest),(target,expect)]').replace(' libs(L,M,xn,mn)',""" libs(L,M,xn,mn)
 read(G/'V9AV1/libv9hdr10sync.dylib','3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83')
 need(tree(W/'回退'/q8.name)==q8Manifest,'local rollback')""")
Path('switch.py').write_text(s)
sim=(base/'simulate.py').read_text().replace('s.q7,s.w1)','s.q7,s.w1,s.q8)').replace("('config.plist',s.was),","('config.plist',s.was),(s.w1back,s.w1config),")
Path('simulate.py').write_text(sim)
