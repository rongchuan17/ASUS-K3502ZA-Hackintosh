from pathlib import Path
s=Path('late.mm').read_text().replace('48u','128u').replace('k<48;','k<128;').replace('23000+','34000+').replace('[]={0,1,2,2,1,0}', '[]={0,1,2,2,1,0,0,1,2,1,2,0,2,0,1,0,2,1,2,1,0,1,0,2}').replace('modes[i%6]', 'modes[i%24]').replace('i<30','i<24')
assert '128u' in s and 'k<128;' in s
Path('longer.mm').write_text(s)
s=Path('late_run.py').read_text().replace("['./late']","['./longer']").replace('==30','==24')
Path('longer_run.py').write_text(s)
