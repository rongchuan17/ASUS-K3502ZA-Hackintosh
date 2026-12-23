from evidence import *
import shutil,difflib
lab=w/'候选/kernel-cross41'
def tree(d):return {str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}
def sub(s,k,v):
 check(s.count(k)==1,k);return s.replace(k,v)
def generate():
 original=src/'source'
 check(tree(original)==json.loads((src/'candidate-build/source-manifest-after.json').read_text()),'baseline')
 changes={}
 k='ASUSBcsBatchTrace.hpp';s=(original/k).read_text()
 s=sub(s,'    void endWrite() { __atomic_store_n(&writer,0u,__ATOMIC_RELEASE); }','''    // Bit 0 owns the current append. Bit 1 transfers finalization to that
    // writer. No timeout thread waits for a preempted submitter.
    void endWrite() {
        uint32_t owned=1u;
        if (!__atomic_compare_exchange_n(&writer,&owned,0u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)
            && owned==3u) finishFreeze();
    }''')
 mark='        const uint32_t count=__atomic_load_n(&next,__ATOMIC_ACQUIRE);'
 s=sub(s,mark,'''        __atomic_store_n(&faultIndex,index,__ATOMIC_RELAXED);
        __atomic_store_n(&faultStamp,stamp,__ATOMIC_RELAXED);
        if (__atomic_fetch_or(&writer,2u,__ATOMIC_ACQ_REL)==0u) finishFreeze();
    }
private:
    void finishFreeze() {
        const uint32_t index=__atomic_load_n(&faultIndex,__ATOMIC_RELAXED);
        const uint32_t stamp=__atomic_load_n(&faultStamp,__ATOMIC_RELAXED);
'''+mark)
 s=sub(s,'''        __atomic_store_n(&faultIndex,index,__ATOMIC_RELAXED);
        __atomic_store_n(&faultStamp,stamp,__ATOMIC_RELAXED);
        __atomic_store_n(&reserved,hit?1u:2u,__ATOMIC_RELAXED);''','''        __atomic_store_n(&reserved,hit?1u:2u,__ATOMIC_RELAXED);
        __atomic_store_n(&writer,0u,__ATOMIC_RELEASE);''')
 changes[k]=s
 k='kern_gen11.cpp';s=(original/k).read_text()
 s=sub(s,'v9be2-rcs-bounded-restore','v9be2-cross41')
 s=sub(s,'#include "ASUSUiTimeoutDiag.hpp"','#include "ASUSCrossWait.hpp"\n#include "ASUSUiTimeoutDiag.hpp"')
 changes[k]=s
 k='ASUSUiTimeoutInstall.hpp';s=(original/k).read_text()
 mark='    RouteRequestPlus routes[]={'
 s=sub(s,mark,'''    if (auto *cross=OSData::withBytesNoCopy(&ASUSCrossWait::buffer,sizeof(ASUSCrossWait::buffer))) {
        ASUSCrossWait::enabled=root->setProperty("asus-cross-wait-v1",cross);
        cross->release();
    }
'''+mark)
 changes[k]=s
 k='ASUSUiTimeoutDiag.hpp';s=(original/k).read_text()
 mark='    scope=rec;'
 s=sub(s,mark,'''    // Only the timeout owner records this window. Busy-path calls stay native.
    auto *cross = ASUSCrossWait::begin(rec->index,entrySnap.entryEpoch,entrySnap.seq);
    auto reader = [](uint64_t ptr,uint64_t off,auto &v){return read(ptr,off,v);};
    if (cross) ASUSCrossWait::observe(cross->before,rec->before,schedulerVtable,reader);
'''+mark)
 mark='    observeEngineTimeout(*rec);'
 s=sub(s,mark,'''    if (cross) {
        ASUSCrossWait::observe(cross->after,rec->after,schedulerVtable,reader);
        ASUSCrossWait::finish(*cross,ASUSWakeEpochTrace::currentEpochValue(),result!=nullptr);
    }
'''+mark)
 changes[k]=s
 changes['ASUSCrossWait.hpp']=(t/'ASUSCrossWait.hpp').read_text()
 check(not lab.exists(),'preserve')
 shutil.copytree(original,lab/'source')
 (lab/'build.py').write_text(sub((src/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZACross41.kext'))
 diff=''
 for k,s in changes.items():
  prev=original/k
  (lab/'source'/k).write_text(s)
  diff+=''.join(difflib.unified_diff(prev.read_text().splitlines(True) if prev.exists() else [],s.splitlines(True),'a/'+k if prev.exists() else '/dev/null','b/'+k))
 (lab/'changes.diff').write_text(diff)
if __name__=='__main__':generate()
