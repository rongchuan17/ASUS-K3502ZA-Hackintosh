from pathlib import Path
s=next(Path('..').glob('173-*/候选/source/libxedrv_v24.m')).read_text()
for a,b in [
 ('enum { XE_BYTE_DATA','''static __thread unsigned experiment;
__attribute__((visibility("default"))) void labMode(unsigned m){experiment=m;}
enum { XE_BYTE_DATA'''),
 ('if (pat4 && r.length<=XE_BYTE_DATA','if ((experiment&2) && pat4 && r.length<=XE_BYTE_DATA'),
 ('tmp = cb && dev && n<=16384u','tmp = (experiment&1) && cb && dev && n<=16384u')]:
 assert s.count(a)==1
 s=s.replace(a,b)
Path('lab/experiment.m').write_text(s)
f=next(Path('..').glob('175-*/front.mm')).read_text()
for a,b in [('frames=96','frames=160'),('static int prepare','static void (*modeSet)(unsigned);static const char *order;\nstatic int prepare'),(' assert(lib);',' assert(lib);modeSet=(decltype(modeSet))dlsym(lib,"labMode");assert(modeSet);order=getenv("ORDER");assert(order&&strlen(order)==4);'),('if(k<0||k>=frames)return;','if(k<0||k>=frames)return;modeSet(order[k/40]-48);'),('[e endEncoding];','[e endEncoding];modeSet(0);'),('n<132','n<196')]:
 assert a in f
 f=f.replace(a,b)
Path('front.mm').write_text(f)
