#include "ReaderCore.h"
void jr_export_input(void *out,const JRWriter *w,uint64_t physical,uint32_t line) {
    jr_make_input((JRInput*)out,&w->header,physical,line);
}
