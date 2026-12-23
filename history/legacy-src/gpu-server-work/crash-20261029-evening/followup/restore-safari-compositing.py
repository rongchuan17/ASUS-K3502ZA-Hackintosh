#!/usr/bin/env python3
"""仅恢复本轮Safari加速合成偏好，不结束Safari。"""
from pathlib import Path
import subprocess,plistlib,json
here=Path(__file__).resolve().parent
old=plistlib.loads((here/'safari-compositing-before.plist').read_bytes());domain=old['domain'];key=old['key']
assert domain=='com.apple.Safari' and key=='WebKitPreferences.acceleratedCompositingEnabled'
r=subprocess.run(['/usr/bin/defaults','read',domain,key],capture_output=True,text=True)
assert r.returncode==0 and r.stdout.strip()=='0','偏好已被其他操作更改，请先核对'
if not old['existed']:args=['delete',domain,key]
else:
 value=old['value']
 if isinstance(value,bool):args=['write',domain,key,'-bool','true' if value else 'false']
 elif isinstance(value,int):args=['write',domain,key,'-int',str(value)]
 elif isinstance(value,str):args=['write',domain,key,'-string',value]
 else:raise ValueError('原偏好类型需要人工核对')
subprocess.run(['/usr/bin/defaults',*args],check=True)
p=here/'safari-compositing-control.json';d=json.loads(p.read_text());d['state']='restored-awaiting-user-quit-and-reopen-safari';p.write_text(json.dumps(d,ensure_ascii=False,indent=2))
print('原Safari偏好已恢复；下次退出并重新打开Safari后采用。')
