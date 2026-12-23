from pathlib import Path
import difflib
src=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
s=src.replace('libxedrv v25 (derived from v24)','libxedrv v28 (derived from v25)').replace('v25-mipqueue','v28-smallcopy')
p=s.index('static void w_b2b(')
s=s[:p]+Path('工具/lease.m').read_text()+s[p:]
s=s.replace('  id<MTLBuffer> tmp = cb ? xe_tmp_get(dev, tier, &tmpSz) : nil;', '''  NSUInteger base=0;
  id<MTLBuffer> tmp = cb && dev && n<=16384u ? xe_pack_buffer(cb,dev,n,&base) : nil;
  BOOL grouped = tmp!=nil;
  if (!grouped && cb) { base=0; tmp=xe_tmp_get(dev,tier,&tmpSz); }''').replace('t = (so + off + 4) & 63;', 't = base + ((so + off + 4) & 63);').replace('  [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; xe_tmp_put','  if (!grouped) [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; xe_tmp_put')
assert s.count('if (!grouped)')==1 and s.count('t = base +')==1
Path('候选/source/libxedrv_v24.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True))))
for n,v in [('base',src),('new',s)]:
 Path('证据/'+n+'.inc').write_text(v[v.index('#define XE_PAT_LEN '):v.index('static uint64_t g_stat_b2b_aligned_calls')]+v[v.index('static uint64_t g_stat_b2b_aligned_calls'):v.index('static int g_copia_nativa')].split('static inline ')[0]+v[v.index('static inline BOOL xe_is_igblit'):v.index('static int g_copia_nativa')].split('static inline XeDevBlitCache*')[0]+ 'static inline XeDevBlitCache*'+ v.split('static inline XeDevBlitCache*')[1].split('\n}')[0]+'\n}\n'+v[v.index('static int g_copia_nativa'):v.index('void xedrv_get_cache_stats')].rsplit('__attribute__',1)[0])
