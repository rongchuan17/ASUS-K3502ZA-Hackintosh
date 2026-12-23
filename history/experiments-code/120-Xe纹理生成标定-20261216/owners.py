from pathlib import Path
s=Path('observer.c').read_text().replace('k<4;k++','k<12;k++').replace('next+=2000000','next+=3000000')
s=s.replace('if(!nq)return 6;', 'if(!nq)return 6;')
Path('owners.c').write_text(s)
