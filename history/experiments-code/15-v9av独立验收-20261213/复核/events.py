import subprocess as sp,datetime,json,re
now=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
p='(process=="kernel" AND (eventMessage CONTAINS[c] "GPURestart" OR eventMessage CONTAINS[c] "IntelAccelerator" OR eventMessage CONTAINS[c] "waitForStamp" OR eventMessage CONTAINS[c] "GPU Hang" OR eventMessage CONTAINS[c] "GPU Reset" OR eventMessage CONTAINS[c] "channel restart")) OR (process=="WindowServer" AND (eventMessage CONTAINS[c] "woke on GPU" OR eventMessage CONTAINS[c] "GPU reset" OR eventMessage CONTAINS[c] "IOFBSetDisplayModeAndDepth" OR eventMessage CONTAINS[c] "GPU Restart"))'
lines=sp.check_output(['/usr/bin/log','show','--start','2026-12-13 22:47:34','--end',now,'--style','compact','--info','--predicate',p],text=True,timeout=130)
print('end',now)
for s in lines.splitlines():
 if re.search(r'GPURestart|GPU Restart|channel restart|waitForStamp|GPU hang|GPU reset|woke on GPU|IOFBSetDisplayModeAndDepth|timeout waiting',s,re.I):print(s.split('IOService:')[0][:360])
