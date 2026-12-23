from fault import *
import shutil,difflib
lab=w/'候选/kernel-ccs40'
def tree(d):return {str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}
def sub(s,k,v,n=1):
 check(s.count(k)==n,k);return s.replace(k,v)
def setup():
 check(tree(src/'source')==json.loads((src/'candidate-build/source-manifest-after.json').read_text()),'source')
 if lab.exists():
  check(not (lab/'candidate-build').exists() and not (lab/'changes.diff').exists(),'output exists')
  check(tree(lab/'source')|{'kern_gen11.cpp':sha(src/'source/kern_gen11.cpp')}==tree(src/'source'),'unfinished tree')
 else:shutil.copytree(src/'source',lab/'source')
 (lab/'build.py').write_text(sub((src/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZACcs40.kext'))
 k=lab/'source/kern_gen11.cpp';k.write_text(sub((src/'source/kern_gen11.cpp').read_text(),'v9be2-rcs-bounded-restore','v9be2-ccs40-budget'))
 h=lab/'source/ASUSCsbSemWaitFix.hpp';s=h.read_text()
 s=sub(s,'// ASUS K3502ZA V9as:', '''// CCS40: key the short retry budget to the submitting EL0 tail. Advancing
// a queued image is not evidence of execution. Bound aggregate retries
// while the same CCS context HEAD stays put, even if either tail changes.
// ASUS K3502ZA V9as:''')
 s=sub(s,'''	const bool sameRingPos =
	    (eg.stagnantCount > 0 || eg.sameCount > 0) &&
	    eg.lastCtxId == ctxId &&
	    eg.lastHead == imgHead &&
	    eg.lastTail == imgTail;''','''	const bool compute = eng == 1u;
	const uint32_t workTail = compute ? el0Tail : imgTail;
	const bool sameHead = (eg.stagnantCount > 0 || eg.sameCount > 0) &&
	    eg.lastCtxId == ctxId && eg.lastHead == imgHead;
	const bool sameRingPos = sameHead && eg.lastTail == workTail;
	const bool stagnant = compute ? sameHead : sameRingPos;''')
 s=sub(s,'if (sameRingPos && eg.stagnantCount','if (stagnant && eg.stagnantCount')
 s=sub(s,'} else if (sameRingPos) {','} else if (stagnant) {\n\t\t\teg.lastTail = workTail;')
 s=sub(s,'// Real forward progress (ctxId, imgHead, or imgTail changed): reset both counters.', '// Start a new guard interval for this context and position.')
 s=sub(s,'eg.lastTail = imgTail;', 'eg.lastTail = workTail;',2)
 s=sub(s,'if (!sameRingPos) {','if (!stagnant) {')
 h.write_text(s)
 diff=''
 for x in (h,k):
  before=(src/'source'/x.name).read_text().splitlines(True)
  diff+=''.join(difflib.unified_diff(before,x.read_text().splitlines(True),'a/'+x.name,'b/'+x.name))
 (lab/'changes.diff').write_text(diff)
if __name__=='__main__':setup()
