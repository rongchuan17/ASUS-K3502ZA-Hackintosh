from context import *
save(out/'start.json',initial['state'])
for name in ['bench','mix','suite','reference','audit_draw','collect']:
 s=(tool/(name+'.py')).read_text()
 s=s.replace('from base import *','from context import *').replace('from mix import *','from mix421 import *')
 s=s.replace("tool.parent/'候选/metal-v420/libv9mtlinitfix.dylib'",'candidate')
 s=s.replace('08de196c3f2d79f941d224b24f9ec867633341c653087cf603267623472d9bc4',digest)
 s=s.replace('V420','V421').replace('v420','v421').replace('v4.20','v4.21')
 (scripts/(name+'421.py')).write_text(s)
