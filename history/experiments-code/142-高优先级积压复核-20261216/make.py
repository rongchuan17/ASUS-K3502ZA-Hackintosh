from pathlib import Path
import shutil
base=next(Path('..').glob('134-*/候选/gt1'))
out=Path('候选/q6')
src=out/'source'
shutil.copytree(base/'source',src)
(out/'build.py').write_text((base/'build.py').read_text().replace('Q5Slot3GT1','Q5Slot3GT1Q6'))
def edit(file,pairs):
 p=src/file;s=p.read_text()
 for a,b in pairs:
  assert s.count(a)==1,a
  s=s.replace(a,b)
 p.write_text(s)
edit('AsusQ5.hpp',[
('    uint32_t value;', '''    uint32_t value;
    // Observe tier zero, bit 1 only. Never inspect a masked channel pointer.
    uint32_t state;
    uint64_t startNs;
    void begin(uint64_t mask,uint64_t waiting,bool throttled,int32_t credits) {
        const unsigned positive=credits<=0?0u:credits>15?15u:unsigned(credits);
        state=unsigned((mask>>1)&1u)|(unsigned(waiting&2u))|
              (unsigned(throttled)<<2)|(positive<<12);
    }
    void refresh(uint64_t mask,uint64_t waiting) {
        state=(state&~0x38u)|8u|(unsigned(mask&2u)<<3)|(unsigned(waiting&2u)<<4);
    }
    void probe(unsigned flag) { state|=flag; }
    uint32_t detail(uint64_t ns) const {
        const uint64_t us=startNs && ns>=startNs?(ns-startNs)/1000:65535u;
        return state|(uint32_t(us>65535?65535:us)<<16);
    }'''),
('uint64_t count,words[2048];','uint64_t count,words[2048],details[2048];'),
('        __atomic_store_n(&words', '''        const uint64_t detail=((i+1)<<32)|c.detail(ns);
        __atomic_store_n(&details[i%2048],detail,__ATOMIC_RELEASE);
        __atomic_store_n(&words'''),
('    void snapshot(','''    void snapshotDetails(uint64_t (&out)[2050]) const {
        out[0]=__atomic_load_n(&count,__ATOMIC_ACQUIRE);
        for(unsigned j=0;j<2048;j++)out[j+1]=__atomic_load_n(&details[j],__ATOMIC_ACQUIRE);
        out[2049]=__atomic_load_n(&count,__ATOMIC_ACQUIRE);
    }
    void snapshot(''')])
edit('ASUSRcsPriSched.hpp',[
('auto finishIdle =','if (choice) choice->begin(orig[0],waitMask,thr && thr[0],*tierCredits[0]);\n\tauto finishIdle ='),
('if (!ch) {','const bool watch = choice && p==0 && bit==1;\n            if (!ch) {\n                if(watch) choice->probe(64u);'),
('if (samples) ++samples->emptyProbes;', 'if(watch) choice->probe(origHead==tail?128u:256u);\n                if (samples) ++samples->emptyProbes;'),
('const uint64_t pick = 1ULL << bit;', 'if(watch) choice->probe(512u);\n            const uint64_t pick = 1ULL << bit;'),
('outRet = 0;', 'if(watch) choice->probe(1024u);\n            outRet = 0;'),
('start = cursor();\n\t\t\trem =', 'if(choice) choice->refresh(orig[0],waiting);\n            start = cursor();\n\t\t\trem =')])
a='svc->setProperty("xe-q5-trace",choices,sizeof(choices));'
edit('kern_gen11.cpp',[('q5-slot3-gt1','q5-slot3-gt1-q6'),('AsusQ5::Choice choice{};', 'AsusQ5::Choice choice{};\n        choice.startNs=mach_absolute_time();'),(a,a+'''
                static uint64_t detail[2050]={};
                q5.snapshotDetails(detail);
                svc->setProperty("xe-q6-trace",detail,sizeof(detail));''')])
s=(base.parents[1]/'verify.py').read_text().replace('129-*/候选/q5','134-*/候选/gt1').replace("Path('候选/gt1","Path('候选/q6").replace("'AsusGT1.hpp'","'AsusQ5.hpp','ASUSRcsPriSched.hpp'")
Path('verify.py').write_text(s)
