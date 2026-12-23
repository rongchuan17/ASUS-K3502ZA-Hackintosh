from pathlib import Path
import subprocess,shlex,json
p=Path(__file__).with_name('manage-native-policy.py')
cmd=shlex.join(['/usr/bin/python3',str(p),'--restore'])
r=subprocess.run(['/usr/bin/osascript','-e','do shell script '+json.dumps(cmd,ensure_ascii=False)+' with administrator privileges'],capture_output=True,text=True)
print(r.stdout,r.stderr)
raise SystemExit(r.returncode)
