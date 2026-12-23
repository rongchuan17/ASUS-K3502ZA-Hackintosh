from pathlib import Path
p=next(Path('..').glob('102-*/候选/q2/source/kern_gen11.cpp'))
s=p.read_text().replace('q2-slot3','q3-slot3')
def patch(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
patch('static uint64_t gXeEngBusyStartNs', '#include "AsusQ3.hpp"\nstatic AsusQ3::Trace q3{};\nstatic uint64_t gXeEngBusyStartNs')
patch('uint64_t expectedZero = 0ULL;\n\t\t\t__atomic_compare_exchange_n(&gXeEngBusyStartNs','q3.submit(c28[0],subNs);\n\t\t\tuint64_t expectedZero = 0ULL;\n\t\t\t__atomic_compare_exchange_n(&gXeEngBusyStartNs')
patch('static void xeCsbA2I(void *that, const uint32_t *e) {','''static inline AsusQ3::Sample q3Begin(void *that,bool complete){
    auto *desc=that?*reinterpret_cast<uint8_t **>(static_cast<uint8_t *>(that)+0x28):nullptr;
    unsigned eng=xeKptr(reinterpret_cast<uint64_t>(desc))?desc[0]:255u;
    return q3.begin(eng,mach_absolute_time(),complete);
}
static void xeCsbA2I(void *that, const uint32_t *e) {''')
for arg,cond in [('patched','false'),('e','e && e[0]==0x18u')]:
 line=f'FunctionCast(xeCsbA2I, gOrgCsbA2I)(that, {arg});'
 patch(line,f'auto phase=q3Begin(that,{cond});\n    '+line+'\n    q3.finish(phase,mach_absolute_time());')
a='svc->setProperty("xe-q2-trace",snap,sizeof(snap));'
patch(a,a+'''
                static uint64_t phases[1032]={};
                phases[0]=__atomic_load_n(&q3.count,__ATOMIC_ACQUIRE);
                for(unsigned j=0;j<3;j++){
                    phases[1+j]=__atomic_load_n(&q3.calls[j],__ATOMIC_RELAXED);
                    phases[4+j]=__atomic_load_n(&q3.changed[j],__ATOMIC_RELAXED);
                }
                for(unsigned j=0;j<1024;j++)phases[7+j]=__atomic_load_n(&q3.words[j],__ATOMIC_ACQUIRE);
                phases[1031]=mach_absolute_time();
                svc->setProperty("xe-q3-trace",phases,sizeof(phases));''')
Path('候选/q3/source/kern_gen11.cpp').write_text(s)
