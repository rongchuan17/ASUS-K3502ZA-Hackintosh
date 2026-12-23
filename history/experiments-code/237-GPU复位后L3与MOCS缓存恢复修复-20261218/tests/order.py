from pathlib import Path
import subprocess as sp,hashlib
d=next(Path('..').glob('230-*/captures/20261217-223427-*'))
b=next(d.glob('179751830*gpu-reset-v1.bin')).read_bytes()
assert hashlib.sha256(b).hexdigest()=='d0d151a632ed0bae5ca67e16813e0cb11a192c2f9aacc87c2d6231c58243b354'
t=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics').read_bytes()
assert hashlib.sha256(t).hexdigest()=='1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2'
Path('tmp/fixture').write_bytes(b[32:416]+t[0xb0110:0xb0590]+t[0xbee00:0xbee90])
src=Path('source/kern_gen11.cpp').read_text()
def get(a,z):
 p=src.index(a);return src[p:src.index(z,p)]
parts=[get('static int gRecOn =','int gXeGtAdaptive ='),get('uint32_t gRec801Seen =','uint64_t gXeFwHoldNs'),get('static uint64_t gRecPostSerial =','// Called under gFwGraceLock.'),get('static inline bool xeRecList(','// ─── xe/gpurec2'),get('#include "ASUSSharedResetOrder.hpp"','static bool xeRecResubmitPendingIfDropped('),get('static bool xeRecResetGraphicsEngine(void *ring, void *ctx) {','// Route installer (called from processKext)')]
s=Path('tests/order.cpp').read_text().replace('/*DRIVER*/','\n'.join(parts))
Path('tmp/order.cpp').write_text(s)
for label,opts in [('O2',['-O2']),('ASAN_UBSAN',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
 print(label,flush=True)
 out='tmp/order-'+label
 sp.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-Wno-unused-variable','-Wno-unused-function','-Isource','-Itests',*opts,'tmp/order.cpp','-o',out],check=True)
 sp.run([out],check=True)
