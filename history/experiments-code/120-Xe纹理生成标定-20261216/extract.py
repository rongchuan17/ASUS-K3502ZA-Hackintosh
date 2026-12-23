from pathlib import Path
s=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
Path('base.h').write_text(s[s.index('static long g_mip_n;'):s.index('static id w_nc3(')])
