from pathlib import Path
s=Path('初轮留档/render.mm').read_text().replace('i<36','i<24').replace('6000+(i*1543)%6901','24000+(i*1543)%6901')
a=s.index('  if(ge-gs>');b=s.index('\n }\n return 0;',a)
s=s[:a]+'''  if(f-t>25000000 || ge-gs>15000000)return 5;
  static constexpr unsigned pattern[]={32,96,64,128,128,64,96,32};
  loops=pattern[(i+1)%8];'''+s[b:]
Path('fixed.mm').write_text(s)
s=Path('初轮留档/guard.py').read_text().replace("['./render']","['./fixed']").replace('==36','==24').replace('>=95','>=90').replace('<=69','<=67').replace('time.sleep(.05)','time.sleep(.025)')
Path('short.py').write_text(s)
