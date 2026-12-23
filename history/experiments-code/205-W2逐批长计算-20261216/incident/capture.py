from reader import *
from pathlib import Path
for tag in 'ccs-timeout-v2 wait-map-v1 gpu-reset-v1 ui-timeout-v1 timeout-stranded-diag-v1 cross-wait-v1 wake-epoch-v1 bcs-wake-source-v1 task-link-v1 bcs-recent-v1'.split():
 key=string(None,('asus-'+tag).encode(),0x08000100)
 obj=get(root,key,None,0)
 if not obj:continue
 assert kind(obj)==dataType
 b=c.string_at(ptr(obj),length(obj))
 with open(tag+'.bin','xb') as f:f.write(b)
 print(tag,len(b),struct.unpack_from('<6I',b))
 release(obj)
