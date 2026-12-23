#include "ASUSBcsVisibility.hpp"
#include <cassert>
#include <cstdio>
#include <map>
#include <string>
#define arrsize(a) (sizeof(a)/sizeof(*a))
struct Service{
 std::map<std::string,uint32_t> m;
 bool setProperty(const char *key,uint32_t val,int){m[key]=val;return true;}
};
int main(){
 Service service;auto *svc=&service;
 uint64_t lastDiagVals[320]={};
 bool diagPublishedOnce=false;
 for(unsigned t=0;t<3;t++){
  auto &st=ASUSBcsVisibility::stats;
  if(t==1){st.first.reason=4;st.first.slot=1;st.first.entry=1;st.state=2;}
size_t slot = 0;
			bool allPublished = true;
			auto pub32 = [&](const char *key, uint32_t val) {
				const size_t idx = slot++;
				if (idx >= arrsize(lastDiagVals)) { allPublished = false; return; }
				if (!diagPublishedOnce || lastDiagVals[idx] != val) {
					if (svc->setProperty(key, val, 32)) {
						lastDiagVals[idx] = val;
					} else {
						allPublished = false;
					}
				}
			};
			{auto &v=ASUSBcsVisibility::stats;
                pub32("xe-bcs4-count",__atomic_load_n(&v.count,__ATOMIC_RELAXED));
                pub32("xe-bcs4-stable",__atomic_load_n(&v.stable,__ATOMIC_RELAXED));
                pub32("xe-bcs4-expired",__atomic_load_n(&v.expired,__ATOMIC_RELAXED));
                pub32("xe-bcs4-moved",__atomic_load_n(&v.moved,__ATOMIC_RELAXED));
                pub32("xe-bcs4-pointer",__atomic_load_n(&v.pointer,__ATOMIC_RELAXED));
                pub32("xe-bcs4-active",__atomic_load_n(&v.active,__ATOMIC_RELAXED));
                pub32("xe-bcs4-confirmed",__atomic_load_n(&v.confirmed,__ATOMIC_RELAXED));
                if(__atomic_load_n(&v.state,__ATOMIC_ACQUIRE)==2){
                    pub32("xe-bcs4-first-reason",v.first.reason);
                    pub32("xe-bcs4-first-slot",v.first.slot);
                    pub32("xe-bcs4-first-entry",v.first.entry);
                    pub32("xe-bcs4-first-before",v.first.before);
                    pub32("xe-bcs4-first-after",v.first.after);
                    pub32("xe-bcs4-first-incoming",v.first.incoming);
                    pub32("xe-bcs4-first-lo",v.first.lo);
                    pub32("xe-bcs4-first-hi",v.first.hi);
                    pub32("xe-bcs4-first-lastLo",v.first.lastLo);
                    pub32("xe-bcs4-first-lastHi",v.first.lastHi);
                    pub32("xe-bcs4-first-polls",v.first.polls);
                    pub32("xe-bcs4-first-refreshed",v.first.refreshed);
                    pub32("xe-bcs4-first-nativeType",v.first.nativeType);
                    pub32("xe-bcs4-first-nativeId",v.first.nativeId);
                }
            }
            
  pub32("xe-rcs-q-empty-probes",t?11:4);
  assert(allPublished);
  diagPublishedOnce=true;
  printf("round %u slots %zu reason %u expected 4 after anomaly, empty %u expected 11 after anomaly\n",t,slot,svc->m["xe-bcs4-first-reason"],svc->m["xe-rcs-q-empty-probes"]);
  if(t==1)assert(svc->m["xe-bcs4-first-reason"]==0);
  if(t)assert(svc->m["xe-rcs-q-empty-probes"]==11);
 }
}
