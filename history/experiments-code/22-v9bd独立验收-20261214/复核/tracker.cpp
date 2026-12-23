#include <cstdio>
#include "ASUSRcsResetWa.hpp"
using namespace ASUSRcsResetWa;
int main() {
 Diag801Record a{};
 armPostResetTracker(a,true,1000000,true,0x23);
 armPostResetTracker(a,true,2000000,true,0x24);
 bool old=onRcsCsbComplete(a,0x23,2100000);
 bool current=onRcsCsbComplete(a,0x24,2200000);
 printf("different context: old accepted=%d current accepted=%d mismatch=%u seq=%u\n",old,current,a.ctxMismatchIgnoredCount,a.last801CompletedResetSeq);
 Diag801Record b{};
 armPostResetTracker(b,true,1000000,true,0x23);
 armPostResetTracker(b,true,2000000,true,0x23);
 bool stale=onRcsCsbComplete(b,0x23,1900000);
 bool next=onRcsCsbComplete(b,0x23,2300000);
 printf("same context, completion timestamp before second reset: accepted=%d later accepted=%d orig=%u credited_seq=%u latency_us=%llu\n",stale,next,b.sig801OrigWorkCompletedCount,b.last801CompletedResetSeq,(unsigned long long)b.last801PostCbLatencyUs);
 Diag801Record c{};
 armPostResetTracker(c,true,2000000,false,0);
 bool sub=onRcsPostResetSubmit(c,0x40,2100000);
 bool early=onRcsCsbComplete(c,0x40,2050000);
 printf("first new submit: submitted=%d earlier completion accepted=%d post=%u orig=%u\n",sub,early,c.sig801PostCbCompletedCount,c.sig801OrigWorkCompletedCount);
 return old||!current||!sub;
}
