"""Create a separate offline-only source tree from the frozen v9be2 build."""
from pathlib import Path
import json,hashlib,shutil,subprocess as sp,difflib
root=Path(__file__).resolve().parents[1]
parent=root.parent
ref=next(parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2'
obs=next(parent.glob('31-v9be2并发*'))/'候选/ccs-observer/observer.diff'
k=root/'候选/kernel-v9be2-ccs'
src=k/'source'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(b,m):
 if not b:raise ValueError(m)
def manifest(d):return {str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}
old=json.loads((ref/'candidate-build/source-manifest-after.json').read_text())
require(old==manifest(ref/'source'),'source manifest')
require(not k.exists(),'new folder required')
shutil.copytree(ref/'source',src)
sp.run(['/usr/bin/patch','-p1','-i',str(obs)],cwd=src,check=True)
shutil.copyfile(root/'工具/ASUSCcsRestoreCheck.hpp',src/'ASUSCcsRestoreCheck.hpp')
p=src/'kern_gen11.cpp'
s=p.read_text()
def sub(a,b):
 global s
 require(s.count(a)==1,a)
 s=s.replace(a,b)
sub('v9be2-ccs-observer-local','v9be2-ccs-restore-lab1')
sub('#include "ASUSResetPendingReplay.hpp"','#include "ASUSResetPendingReplay.hpp"\n#include "ASUSCcsRestoreCheck.hpp"')
sub('static volatile uint32_t gRecExFix =','static uint32_t gRecCcsRestoreResult = 0, gRecCcsRestoreActions = 0;\nstatic volatile uint32_t gRecExFix =')
key='\t\t\tpub32("xe-ccs-timeout-seen-mask",'
sub(key,'''\t\t\tpub32("xe-rec-ccs-hws-result", __atomic_load_n(&gRecCcsRestoreResult,__ATOMIC_RELAXED));
\t\t\tpub32("xe-rec-last-actions", __atomic_load_n(&gRecCcsRestoreActions,__ATOMIC_RELAXED));
'''+key)
sub('static void xeRecWriteList(','''struct XeRecReadback { uint32_t target, value; };
static XeRecReadback xeRecWriteList(''')
sub('for (uint64_t i = 0; i < n; i++) {\n\t\tuint32_t reg = xeRecReg(d, i), v = getDef(acc, reg);','''uint32_t target = 0;
\tfor (uint64_t i = 0; i < n; i++) {
\t\tuint32_t reg = xeRecReg(d, i), v = getDef(acc, reg);''')
sub('if (!v) v = src[i];\n\t\tif (xeRecMasked(d, i))','if (!v) v = src[i];\n\t\tif (i == 0) target = v;\n\t\tif (xeRecMasked(d, i))')
sub('(void)xeRecRd(mmio, xeRecReg(d, 0));  // posting read','return {target, xeRecRd(mmio, xeRecReg(d, 0))};  // retain the posting read')
sub('gRecExSnapOk = (v[0] & 1) == xeRecCcsOn(acc);','gRecExSnapOk = ASUSCcsRestoreCheck::validMode(v[0], xeRecCcsOn(acc));')
sub('const uint32_t *src = snap[0] ? snap : (gRecGoodOk[sib] ? gRecGood[sib] : snap);\n\t\txeRecWriteList(acc, mmio, sd, sn, src);','''// lost implies a valid pre-reset sibling HWS address. Use this reset's image only.
\t\tconst auto hws = xeRecWriteList(acc, mmio, sd, sn, snap);
\t\tif (own == 0 && sib == 1 && xeRecReg(sd, 0) == 0x1a080u) {
\t\t\tconst bool enabled = xeRecCcsOn(acc) == 1 &&
\t\t\t    ASUSCcsRestoreCheck::validMode(xeRecRd(mmio, kXeRecEx[0]), 1);
\t\t\tccsReadback = ASUSCcsRestoreCheck::check(snap[0], hws.target, hws.value,
\t\t\t    xeRecMasked(sd, 0), confirmedReset, enabled,
\t\t\t    [&]() { return xeRecRd(mmio, xeRecReg(sd, 0)); },
\t\t\t    [&](uint32_t v) { xeRecWr(mmio, xeRecReg(sd, 0), v); });
\t\t}''')
sub('gRecResets++;\n\tuint32_t did = 0;', 'gRecResets++;\n\tuint32_t ccsReadback = ASUSCcsRestoreCheck::NotChecked;\n\tuint32_t did = 0;')
sub('diagRec.did = did; diagRec.exDid', '''// Keep xe-rec-last ABI, expose the action bits separately from HWS address bits.
\t__atomic_store_n(&gRecCcsRestoreActions, did, __ATOMIC_RELAXED);
\t__atomic_store_n(&gRecCcsRestoreResult, ccsReadback, __ATOMIC_RELAXED);
\tdiagRec.reserved = ccsReadback;
\tdiagRec.did = did; diagRec.exDid''')
p.write_text(s)
b=(ref/'build.py').read_text().replace('NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZACcsLab1.kext')
(k/'build.py').write_text(b)
new=manifest(src)
changed=sorted(n for n in new if new[n]!=old.get(n))
require(changed==['ASUSCcsRestoreCheck.hpp','ASUSCcsTimeoutObservation.hpp','ASUSUiTimeoutDiag.hpp','kern_gen11.cpp'],'changed sources')
delta=[]
for n in changed:
 f=ref/'source'/n
 delta.extend(difflib.unified_diff(f.read_text().splitlines(True) if f.exists() else [],(src/n).read_text().splitlines(True),'a/'+n if f.exists() else '/dev/null','b/'+n))
(k/'v9be2-to-lab1.diff').write_text(''.join(delta))
print('baseline files verified',len(old),'changed',changed)
