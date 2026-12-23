// Necessary-condition filter only. Archived records do not contain all
// pre/post Sample fields. Never chase a pointer from a historical dump.
static void records(const char *path,int id){
    FILE *f=fopen(path,"rb");assert(f);
    uint32_t header[8]={};Record r[8]={};
    static_assert(sizeof(Record)==352);
    assert(fread(header,sizeof header,1,f)==1 && fread(r,sizeof r,1,f)==1);
    assert(fgetc(f)==EOF);fclose(f);
    assert(header[0]==0x31474955 && header[1]==1 && header[2]==8 && header[4]==352);
    int partial=0,ccs=0,candidates=0,adjacent=0;
    bool previous[8]={};
    for(unsigned j=0;j<header[3] && j<8;++j){
        auto &a=r[j];if(a.begin!=j+1 || a.end!=j+1){++partial;continue;}
        if(a.index<24||a.index>31)continue;
        ++ccs;
        Recovery::Sample s{};
        s.scheduler=a.before.scheduler;
        // Optimistically grant missing fields the best values compatible with
        // the paused observation. False still rules out this record.
        s.cs=a.active.streamer;s.progress=a.active.progress;s.bank=a.active.current;
        bool possible=Recovery::emptyNative(a,s);
        unsigned ix=a.index-24;
        adjacent+=possible&&previous[ix];previous[ix]=possible;candidates+=possible;
        printf("archive=%d seq=%u idx=%u actual/target=%u/%u poll_calls=%u result_code=%u active_calls=%u nonnull=%u could_be_empty=%d\n",
              id,j+1,a.index,a.before.returned,a.before.submitted,a.before.reserved,a.after.reserved,
              a.activeCalls,unsigned(a.result!=0),int(possible));
    }
    printf("archive=%d incomplete=%d published_ccs=%d possible=%d pairs=%d\n",id,partial,ccs,candidates,adjacent);
    assert(!adjacent);
    if(id==159)assert(ccs==2 && candidates==0);
    if(id==183)assert(ccs==2 && candidates==1);
    if(id==230)assert(ccs==1 && candidates==0);
    if(id==231)assert(!header[3]);
    if(id==0)assert(partial==1 && !ccs);
}
