from pathlib import Path
src=next(Path('..').glob('199-*/候选/w2/source'))
out=Path('候选/q9/source')
p='kern_gen11.cpp'
s=(src/p).read_text()
def edit(a,b,n=1):
 global s
 assert s.count(a)==n,a
 s=s.replace(a,b)
edit('#include "AsusW2.hpp"','#include "AsusW2.hpp"\n#include "AsusQ9.hpp"')
edit('q6-q7-w1-q8-w2"','q6-q7-w1-q8-w2-q9"')
edit('const uint32_t traceId=traceBcs?', '''const bool q9Push=AsusQ9::active(q7Engine);
    const uint32_t traceId=(traceBcs || q9Push)?''')
edit('const uint64_t q7Start=q7Engine==0?mach_absolute_time():0;', '''const uint64_t q7Start=q7Engine==0?mach_absolute_time():0;
    const uint64_t q9Start=q9Push?(q7Start?q7Start:mach_absolute_time()):0;''')
edit('if(q7Start)q7Push.record(AsusQ7::Push,q7Start,mach_absolute_time());','''const uint64_t pushEnd=(q7Start||q9Start)?mach_absolute_time():0;
    if(q7Start)q7Push.record(AsusQ7::Push,q7Start,pushEnd);
    if(q9Start)AsusQ9::buffer.append(AsusQ9::Push,q7Engine,-1,traceId,0,q9Start,pushEnd);''')
for name,typ,k,arg,value in [('xeRbWriteStamp','Stamp','static_cast<uint8_t *>(that)[0x40]','0','stamp'),('xeRbSemPoll','Wait','static_cast<uint8_t *>(that)[0x40]','static_cast<uint32_t>(widx)','value'),('xeRbSubmit','Submit','kind','0','tail')]:
 begin=s.index('static uint64_t '+name+'(');end=s.index('\n}',begin)
 seg=s[begin:end]
 point=next(line for line in seg.splitlines() if 'FunctionCast('+name+',' in line)
 edit(seg,seg.replace(point,f'''    const unsigned q9Kind={k};
    const uint64_t q9Start=AsusQ9::active(q9Kind)?mach_absolute_time():0;
{point}
    if(q9Start)AsusQ9::buffer.append(AsusQ9::{typ},q9Kind,idx,{arg},{value},q9Start,mach_absolute_time());'''))
anchor='bool ok = RouteRequestPlus::routeAll(patcher, index, flipDiag, address, size);'
edit(anchor,anchor+'''
            if (ok && okr && gOrgS5Push && gOrgRbSubmit && gOrgRbSemPoll && gOrgRbWriteStamp &&
                __atomic_load_n(&ASUSUiTimeoutDiag::ready,__ATOMIC_ACQUIRE)) {
                auto *q9Root=IORegistryEntry::getRegistryRoot();
                if (q9Root && !__atomic_load_n(&AsusQ9::enabled,__ATOMIC_ACQUIRE)) {
                    AsusQ9::init();
                    if(auto *q9=OSData::withBytesNoCopy(&AsusQ9::buffer,sizeof(AsusQ9::buffer))) {
                        const bool q9Ok=q9Root->setProperty("asus-xe-q9-v1",q9);
                        q9->release();
                        __atomic_store_n(&AsusQ9::enabled,q9Ok,__ATOMIC_RELEASE);
                    }
                }
            }''')
edit('const uint64_t q9Start=AsusQ9::active(q9Kind)?mach_absolute_time():0;', 'const uint64_t q9Start=AsusQ9::active(q9Kind) && __atomic_load_n(&gAsusBcsReady,__ATOMIC_ACQUIRE)?mach_absolute_time():0;',3)
(out/p).write_text(s)
