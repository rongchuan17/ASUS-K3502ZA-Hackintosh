from observed import *
from reader import fetch
import struct
check('livebefore')
n=0
with open('live.bin','xb') as f:
 for i in range(70):
  b=fetch(1)
  _,_,cap,seq,size,frozen=struct.unpack_from('<6I',b)
  assert not frozen and size==40
  f.write(b)
  if not i%10:print(i,seq,temp(),flush=True)
  time.sleep(.075)
check('liveafter')
