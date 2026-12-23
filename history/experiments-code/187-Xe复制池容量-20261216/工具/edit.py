from pathlib import Path
base=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
assert base.count('#define XE_TMP_T0_CAP  4u')==1
s=base.replace('#define XE_TMP_T0_CAP  4u','#define XE_TMP_T0_CAP  32u').replace('v25-mipqueue','v32-pool32').replace('v25 (derived from v24)','v32 (derived from v25)').replace('max ~4.75 MiB pooled/device','max ~6.51 MiB pooled/device')
Path('候选/source/libxedrv_v24.m').write_text(s)
a=s.index('#define XE_PAT_LEN ');b=s.index('static void xe_pat_transient_put',a)
c=s.index('static inline void xe_tmp_track_inflight(');d=s.index('static void w_b2b(',c)
assert s[a:b]+s[c:d]==next(Path('..').glob('186-*/工具/size.inc')).read_text()
