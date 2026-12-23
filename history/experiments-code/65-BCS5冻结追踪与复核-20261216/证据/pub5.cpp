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
                pub32("xe-bcs5-count",__atomic_load_n(&v.count,__ATOMIC_RELAXED));
                pub32("xe-bcs5-stable",__atomic_load_n(&v.stable,__ATOMIC_RELAXED));
                pub32("xe-bcs5-expired",__atomic_load_n(&v.expired,__ATOMIC_RELAXED));
                pub32("xe-bcs5-moved",__atomic_load_n(&v.moved,__ATOMIC_RELAXED));
                pub32("xe-bcs5-pointer",__atomic_load_n(&v.pointer,__ATOMIC_RELAXED));
                pub32("xe-bcs5-active",__atomic_load_n(&v.active,__ATOMIC_RELAXED));
                pub32("xe-bcs5-confirmed",__atomic_load_n(&v.confirmed,__ATOMIC_RELAXED));
                // Keep cache indices fixed even before the first anomaly.
                const bool ready=__atomic_load_n(&v.state,__ATOMIC_ACQUIRE)==2;
                const ASUSBcsVisibility::Probe blank{};
                const auto &snapshot=ready?v.first:blank;
                pub32("xe-bcs5-first-reason",snapshot.reason);
                pub32("xe-bcs5-first-slot",snapshot.slot);
                pub32("xe-bcs5-first-entry",snapshot.entry);
                pub32("xe-bcs5-first-before",snapshot.before);
                pub32("xe-bcs5-first-after",snapshot.after);
                pub32("xe-bcs5-first-incoming",snapshot.incoming);
                pub32("xe-bcs5-first-lo",snapshot.lo);
                pub32("xe-bcs5-first-hi",snapshot.hi);
                pub32("xe-bcs5-first-lastLo",snapshot.lastLo);
                pub32("xe-bcs5-first-lastHi",snapshot.lastHi);
                pub32("xe-bcs5-first-polls",snapshot.polls);
                pub32("xe-bcs5-first-refreshed",snapshot.refreshed);
                pub32("xe-bcs5-first-nativeType",snapshot.nativeType);
                pub32("xe-bcs5-first-nativeId",snapshot.nativeId);
            }
            
  pub32("xe-rcs-q-empty-probes",t?11:4);
  assert(allPublished);
  diagPublishedOnce=true;
  printf("round %u slots %zu reason %u expected 4 after anomaly, empty %u expected 11 after anomaly\n",t,slot,svc->m["xe-bcs5-first-reason"],svc->m["xe-rcs-q-empty-probes"]);
  if(t==1)assert(svc->m["xe-bcs5-first-reason"]==4);
  if(t)assert(svc->m["xe-rcs-q-empty-probes"]==11);
 }
}
