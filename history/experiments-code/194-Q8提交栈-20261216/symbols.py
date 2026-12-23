from align import *
import subprocess,bisect
path='/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics'
assert 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D' in subprocess.check_output(['dwarfdump','--uuid',path],text=True)
sym=sorted((int(v[0],16),v[2]) for row in subprocess.check_output(['nm','-n',path],text=True).splitlines() if len(v:=row.split())==3 and v[1] in ('t','T'))
def resolve(x):
 i=int(x.split(' + ')[1].split(')')[0])
 assert int(x.split('[0x')[1].split(']')[0],16)-i==0xffffff7f96d27000
 return sym[bisect.bisect_left(sym,(i,))-1][1].split('EP')[0][:80]
