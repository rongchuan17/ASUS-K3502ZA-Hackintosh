from pathlib import Path
p=Path('候选/kernel/source/kern_gen11.cpp')
s=p.read_text().replace('static mach_vm_address_t gOrgCsbDetail', '''#include "ASUSCsbRefresh.hpp"
static uint32_t bgRefresh[3]={}, bgChanged[3]={};
static mach_vm_address_t gOrgCsbDetail''')
i=s.index('                        asm volatile("clflush')
j=s.index('                    }',i)
s=s[:i]+'''                        ASUSCsbRefresh::refresh(hwsPage);
                        __atomic_fetch_add(&bgRefresh[rcs?0:2],1u,__ATOMIC_RELAXED);
'''+s[j:]
s=s.replace('ASUSBcsCsbSettle::Complete)) {','ASUSBcsCsbSettle::Complete || lo==(ASUSCsbRefresh::idle|0x28u))) {')
s=s.replace('if (desc && desc[0]==(rcs?0u:2u)) {','''if(desc && (desc[0]==1 || desc[0]==2) && !(reinterpret_cast<uintptr_t>(hwsPage)&63u)) {
            unsigned eng=desc[0];
            auto rd=[hwsPage](unsigned off){return *reinterpret_cast<volatile uint32_t *>(hwsPage+off);};
            if((eng==1 || eng==2) && ASUSCsbRefresh::suspect(eng,idx,lo,hi,rd)){
                ASUSCsbRefresh::refresh(hwsPage);
                __atomic_fetch_add(&bgRefresh[eng],1u,__ATOMIC_RELAXED);
                if(rd(0x40+8*idx)!=lo || rd(0x44+8*idx)!=hi)
                    __atomic_fetch_add(&bgChanged[eng],1u,__ATOMIC_RELAXED);
                // Count native decoder differences below. Do not poll twice.
                sameBcs=eng==2;
            }
        }
        if (!sameBcs && desc && desc[0]==(rcs?0u:2u) && lo!=(ASUSCsbRefresh::idle|0x28u)) {''')
s=s.replace('pub32("xe-csb3-same-to-wait"', '''pub32("xe-bg-refresh-rcs",__atomic_load_n(&bgRefresh[0],__ATOMIC_RELAXED));
            pub32("xe-bg-refresh-ccs",__atomic_load_n(&bgRefresh[1],__ATOMIC_RELAXED));
            pub32("xe-bg-refresh-bcs",__atomic_load_n(&bgRefresh[2],__ATOMIC_RELAXED));
            pub32("xe-bg-changed-ccs",__atomic_load_n(&bgChanged[1],__ATOMIC_RELAXED));
            pub32("xe-bg-changed-bcs",__atomic_load_n(&bgChanged[2],__ATOMIC_RELAXED));
            pub32("xe-csb3-same-to-wait"''')
s=s.replace('if (ret && gdrst && lost && !kick && own==0)', 'if (ret && gdrst && lost && confirmedReset && !kick)').replace('''        __atomic_store_n(&gWs.renderStart,0ULL,__ATOMIC_RELAXED);
        __atomic_store_n(&gWs.resetNs,ASUSGpuResetDiag::nowNs(),__ATOMIC_RELEASE);''','''        uint64_t oldRender=__atomic_load_n(&gWs.renderStart,__ATOMIC_RELAXED);
        if(oldRender && oldRender<=diagRec.timeBeforeNs)
            __atomic_compare_exchange_n(&gWs.renderStart,&oldRender,0ULL,false,__ATOMIC_RELAXED,__ATOMIC_RELAXED);
        __atomic_store_n(&gWs.resetNs,diagRec.timeBeforeNs,__ATOMIC_RELEASE);''')
p.write_text(s)
