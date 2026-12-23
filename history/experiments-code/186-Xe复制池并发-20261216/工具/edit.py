from pathlib import Path
base=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
def change(s,cap,split):
 s=s.replace('XE_TMP_T0_CAP  4u','XE_TMP_T0_CAP  %du'%cap)
 if not split:return s
 s=s.replace('  id<MTLBuffer> poolT0[','  os_unfair_lock tierLock[3];\n  id<MTLBuffer> poolT0[')
 a=s.index('static id<MTLBuffer> xe_tmp_get(')
 b=s.index('static void w_b2b(',a)
 mid=s[a:b]
 old='''  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc) {'''
 assert mid.count(old)==2
 mid=mid.replace(old,'''  XeDevBlitCache* dc = xe_tmp_cache(dev);
  if (dc && (unsigned)tier < 3u) {
    os_unfair_lock_lock(&dc->tierLock[tier]);''').replace('  }\n  os_unfair_lock_unlock(&g_patm);','    os_unfair_lock_unlock(&dc->tierLock[tier]);\n  }')
 assert mid.count('os_unfair_lock_unlock(&dc->tierLock')==2
 return s[:a]+'''// Device slots are initialized under g_patm and never moved or evicted.
static inline XeDevBlitCache* xe_tmp_cache(id<MTLDevice> dev) {
  static __thread XeDevBlitCache *last;
  if (!dev) return NULL;
  if (last && last->dev == (void*)dev) return last;
  os_unfair_lock_lock(&g_patm);
  last = xe_dev_cache_locked(dev);
  os_unfair_lock_unlock(&g_patm);
  return last;
}
'''+mid+s[b:]
for label,cap,split in [('base',4,False),('lock',4,True),('size',32,False),('both',32,True)]:
 s=change(base,cap,split)
 if label=='both':
  s=s.replace('v25','v31')
  Path('候选/source/libxedrv_v24.m').write_text(s)
 a=s.index('#define XE_PAT_LEN ');b=s.index('static void xe_pat_transient_put',a)
 c=s.index('static inline void xe_tmp_track_inflight(');d=s.index('static void w_b2b(',c)
 Path('工具/'+label+'.inc').write_text(s[a:b]+s[c:d])
