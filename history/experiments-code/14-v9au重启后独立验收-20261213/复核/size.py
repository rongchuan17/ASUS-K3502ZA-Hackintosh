from pathlib import Path
import math
e=Path(__file__).resolve().parents[1]/'证据'
print('w,h,target,kbps,tail4s_kbps,psnr_y,psnr_uv')
for line in (e/'size.txt').read_text().splitlines():
 if line.startswith('dims='):
  w,h=map(int,line[5:].split(','));a=[]
 if line.startswith('f '):
  _,_,t,i,size,k,y,u=map(int,line.split()[1:]);a.append((size,k,y,u))
  if i==179:
   assert len(a)==180
   print(w,h,t,round(sum(z[0] for z in a)/750,2),round(sum(z[0] for z in a[60:])/500,2),round(10*math.log10(w*h*180*255**2/sum(z[2] for z in a)),2),round(10*math.log10(w*h*90*255**2/sum(z[3] for z in a)),2),sep=',')
