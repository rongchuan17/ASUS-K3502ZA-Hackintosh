from pathlib import Path
def source(n):return next(Path('..').glob(str(n)+'-*/候选/source/libxedrv_v24.m')).read_text()
v25,v28,v29=map(source,[68,148,169])
def section(s):
 return s[s.index('static void w_b2b(id s, SEL c, id<MTLBuffer> src, NSUInteger so, id<MTLBuffer> dst, NSUInteger dof, NSUInteger n) {'):s.index('void xedrv_get_cache_stats(')]
start='static void w_b2b(id s, SEL c, id<MTLBuffer> src, NSUInteger so, id<MTLBuffer> dst, NSUInteger dof, NSUInteger n) {'
assert section(v25)==section(v29) and section(v29)
s=v29.replace(section(v25),v28[v28.index('// Each range belongs'):v28.index('void xedrv_get_cache_stats(')]).replace('v29-bytefill','v30-mixed').replace('v29 (derived from v25)','v30 (v28 + v29)')
assert s.count('static char xe_pack_key;')==1 and s.count(start)==1
Path('候选/source/libxedrv_v24.m').write_text(s)
