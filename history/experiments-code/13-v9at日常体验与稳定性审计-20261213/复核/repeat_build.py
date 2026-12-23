from pathlib import Path
f=Path(__file__).resolve().parent;s=(f/'timed.m').read_text()
s=s.replace('if(i%2)return;','if(m->phase%2==0&&i%2)return;')
s=s.replace('sin(m->tick*2)','sin((i/2)*2./60.)')
i=s.index('  if(m->phase==1)[c');j=s.index('m->submit=CACurrentMediaTime()',i)
s=s[:i]+'  [c presentDrawable:dr];'+s[j:]
s=s.replace('int order[]={0,1,2,3,4}','int order[]={0,1,3,2}').replace('j<5;j++','j<4;j++').replace('reverse?4-j:j','reverse?3-j:j').replace('pump(CACurrentMediaTime()+3.0)','pump(CACurrentMediaTime()+3.25)')
(f/'repeat.m').write_text(s)
