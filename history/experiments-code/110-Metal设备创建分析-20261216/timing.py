import subprocess as sp,os,re,statistics as st,json,time
from pathlib import Path
rows=[]
for i,k in enumerate('ABBA'+'BAAB'+'ABBA'):
 env=dict(os.environ,V9AV1_LOG='1',V9MTL_INITFIX_LOG='1')
 for name in ['V9AV1_DISABLE','V9H264ENC_DISABLE','V9HEVCENC_DISABLE']:
  assert name not in env
  if k=='B':env[name]='1'
 p=sp.run(['./device'],capture_output=True,env=env,text=True,timeout=12)
 Path(str(i)+k+'.log').write_text(p.stdout+p.stderr)
 assert p.returncode==0 and 'device Intel(R)' in p.stdout and 'v4.34' in p.stderr
 z=[int(x) for x in re.findall(r'(?:wall_us|user_us|sys_us) (\d+)',p.stdout)]
 assert len(z)==3
 print(i,k,*z,flush=True);rows.append([k,*z])
 time.sleep(1)
for k in 'AB':
 print(k,[st.median(v) for v in zip(*(r[1:] for r in rows if r[0]==k))])
print('A-B pairs',[a[1]-b[1] for a,b in [sorted(rows[i:i+2]) for i in range(0,len(rows),2)]])
