from pathlib import Path
import math,collections,sys
e=Path(__file__).resolve().parents[1]/'证据'
print('trial,codec,pattern,target,frames,kbps,tail6s_kbps,psnr_y,psnr_uv,lowest_y,low_frame')
for n in ['rate','rate-simple','rate-reverse']:
 g=collections.defaultdict(list)
 for line in (e/(n+'.txt')).read_text().splitlines():
  if not line.startswith('f '):continue
  h,m,t,i,b,k,y,u=map(int,line.split()[1:])
  g[h,m,t].append((i,b,k,y,u))
 def psnr(s,pixels):
  return round(10*math.log10(pixels*255**2/s),2) if s else 'inf'
 for (h,m,t),a in g.items():
  assert [r[0] for r in a]==list(range(240))
  worst=max(a,key=lambda r:r[3])
  print(n,['h264','hevc'][h],m,t,len(a),round(sum(r[1] for r in a)/1000,2),round(sum(r[1] for r in a[60:])*8/6000,2),psnr(sum(r[3] for r in a),640*360*240),psnr(sum(r[4] for r in a),640*360*120),psnr(worst[3],640*360),worst[0],sep=',')
