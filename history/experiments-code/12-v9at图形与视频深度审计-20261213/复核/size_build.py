from pathlib import Path
f=Path(__file__).resolve().parent
s=(f/'rate.m').read_text().replace('enum {W=640,H=360,N=240};','enum {N=180};static int W=640,H=360;')
s=s.replace('for(int h=0;h<=1;h++) for(int i=0;i<5;i++)run(h,argc>2?4-i:i);','''int widths[]={640,640,640,1280},heights[]={352,360,368,720};
 for(int j=0;j<4;j++){
 W=widths[j];H=heights[j];
 for(int i=0;i<5;i++){
 printf("dims=%d,%d\\n",W,H);
 run(0,i);
 }
 }''')
(f/'size.m').write_text(s)
