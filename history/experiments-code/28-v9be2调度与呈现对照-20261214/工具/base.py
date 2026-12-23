from pathlib import Path
import sys
tool=Path(__file__).resolve().parent
out=tool.parent/'证据'
sys.path.insert(0,str(next(tool.parents[1].glob('27-v9be呈现时序*/工具'))))
from lib import *
daily.e=w
standard=load(w/'be2-native/native-quiet-r1.conditions.json')['start']['mode']
def verify(credits):
 a=daily.checked()
 check(a['mode']==dict(standard,high_pri_credits=credits) and a['boot']==boot,'configuration')
 return a
def state():
 a=session()
 check(a['runtime_details']['loaded_uuid'].upper()==post.uid and a['runtime_details']['build_tag']==post.tag,'driver')
 check(not any(a['runtime_details']['zero_counters'].values()),'fault')
 return a
if __name__=='__main__':
 s=state();a=verify(16);save(out/'preflight.json',dict(runtime=s,conditions=a))
 print(s['read_at'],s['runtime_details']['loaded_uuid'],a['mode'],a['thermal']['temp'],a['hz'])
