from pathlib import Path
f=Path(__file__).resolve().parent
s=(f/'present.m').read_text().replace('if((m->phase==2||m->phase==4)&&i%2)return;','if(i%2)return;')
s=s.replace('[c presentDrawable:dr];m->submit','''if(m->phase==1)[c presentDrawable:dr atTime:m->target+2.0/120];
  else if(m->phase==2)[c presentDrawable:dr afterMinimumDuration:1.0/60];
  else if(m->phase==3)[c presentDrawable:dr atTime:m->target+1.0/120];
  else [c presentDrawable:dr];m->submit''')
i=s.index(' dispatch_group_async');j=s.index(' int order[]',i)
s=s[:i]+s[j:]
s=s.replace('int order[]={0,1,2,4,3}','int order[]={0,1,2,3,4}')
(f/'timed.m').write_text(s)
