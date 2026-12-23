from watch import *
import shutil,difflib
t=root/'工具';a=root/'证据';src=v/'候选/kernel-cross41';lab=root/'候选/kernel-link43'
def tree(p):return {str(x.relative_to(p)):hashfile(x) for x in p.rglob('*') if x.is_file()}
def sub(s,k,r):
 assert s.count(k)==1,k
 return s.replace(k,r)
def generate():
 base=src/'source';assert tree(base)==json.loads((src/'candidate-build/source-manifest-after.json').read_text())
 changes={'ASUSTaskLink.hpp':(t/'ASUSTaskLink.hpp').read_text()}
 k='kern_gen11.cpp'
 s=sub((base/k).read_text(),'#include "ASUSCrossWait.hpp"','#include "ASUSCrossWait.hpp"\n#include "ASUSTaskLink.hpp"')
 s=sub(s,'v9be2-cross41','v9be2-link43')
 for mark,name,params in [('const uint64_t result = FunctionCast(xeRbWriteStamp, gOrgRbWriteStamp)(that, stamp, b);','Stamp','0u,stamp'),('uint64_t r = FunctionCast(xeRbSubmit, gOrgRbSubmit)(that);','Submit','0u,tail'),('uint64_t r = FunctionCast(xeRbSemPoll, gOrgRbSemPoll)(that, value, widx);','Wait','static_cast<uint32_t>(widx),value')]:
  s=sub(s,mark,'''auto *link43 = ASUSTaskLink::begin(idx,reinterpret_cast<uintptr_t>(that),ASUSTaskLink::'''+name+','+params+''',
        ASUSUiTimeoutDiag::now,ASUSWakeEpochTrace::currentEpochValue);
    '''+mark+'''
    ASUSTaskLink::finish(link43,ASUSUiTimeoutDiag::now);''')
 changes[k]=s
 k='ASUSUiTimeoutDiag.hpp';mark='    const auto snap = ASUSWakeEpochTrace::captureTimeoutEntry(entryNs);'
 changes[k]=sub((base/k).read_text(),mark,mark+'\n    ASUSTaskLink::freeze(idx,entryNs,snap.entryEpoch,snap.seq);')
 k='ASUSUiTimeoutInstall.hpp';mark='    __atomic_store_n(&ready,installed,__ATOMIC_RELEASE);'
 changes[k]=sub((base/k).read_text(),mark,'''    if (installed && ASUSCrossWait::enabled) {
        if (auto *data=OSData::withBytesNoCopy(&ASUSTaskLink::buffer,sizeof(ASUSTaskLink::buffer))) {
            const bool activeLink=root->setProperty("asus-task-link-v1",data);
            data->release();
            __atomic_store_n(&ASUSTaskLink::enabled,activeLink,__ATOMIC_RELEASE);
        }
    }
'''+mark)
 assert not lab.exists()
 shutil.copytree(base,lab/'source')
 (lab/'build.py').write_text(sub((src/'build.py').read_text(),'NootedGreenK3502ZACross41.kext','NootedGreenK3502ZALink43.kext'))
 diff=''
 for k,s in changes.items():
  p=base/k
  (lab/'source'/k).write_text(s)
  diff+=''.join(difflib.unified_diff(p.read_text().splitlines(True) if p.exists() else [],s.splitlines(True),'a/'+k if p.exists() else '/dev/null','b/'+k))
 (lab/'changes.diff').write_text(diff)
if __name__=='__main__':generate()
