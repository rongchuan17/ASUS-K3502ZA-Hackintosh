import sys,json,re
for l in sys.stdin:
 try:x=json.loads(l)
 except:continue
 msg=x.get("eventMessage","")
 if not isinstance(msg,str):continue
 proc=x.get('processImagePath','').split('/')[-1]
 if proc!='WindowServer' and not ('waitForStamp' in msg or 'GPURestart' in msg or 'restart type' in msg or 'IOAcceleratorFamily2' in x.get('senderImagePath','')):continue
 print(x.get('timestamp',''),x.get('machTimestamp'),proc,x.get('processID'),x.get('threadID'),x.get('category','-') or '-',re.sub(r'\s+',' ',msg)[:275] if proc!='WindowServer' and ('waitForStamp' in msg or 'GPURestart' in msg) else '')
