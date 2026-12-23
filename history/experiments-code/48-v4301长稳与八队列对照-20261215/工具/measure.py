from pathlib import Path
p=Path('工具')
s=(p/'mixed.mm').read_text()
def sub(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
sub('struct Data {','''struct Sample {U a,b,c,d,gs,ge;};
static_assert(sizeof(Sample)==48);
static U ticks(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
struct Data {std::vector<Sample> timeline;''')
sub('result.commits.reserve(2*count);','result.commits.reserve(2*count);result.timeline.resize(count);')
sub('double t=ms();[a commit];result.commits.push_back(ms()-t);','auto &x=result.timeline[k];x.a=ticks();[a commit];x.b=ticks();result.commits.push_back((x.b-x.a)*1e-6);')
sub('t=ms();[b commit];result.commits.push_back(ms()-t);','x.c=ticks();[b commit];x.d=ticks();result.commits.push_back((x.d-x.c)*1e-6);')
sub('[a waitUntilCompleted];','[a waitUntilCompleted];x.gs=(U)(a.GPUStartTime*1e9);x.ge=(U)(a.GPUEndTime*1e9);')
sub('if(!q||!h||!image)return 5;', '''if(!q||!h||!image||(image.heap!=nil)!=(getenv("V9MTL_RESOLVE_HEAP")!=NULL))return 5;''')
sub(' printf("MIXED queues=', ''' U pace=0,ptmo=0;
 auto stats=(void(*)(U*,U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_v49_stats");
 if(!stats)return 17;
 stats(NULL,NULL,NULL,&pace,&ptmo);
 FILE* fp=fopen(getenv("OUTFILE"),"wb");if(!fp)return 18;
 for(auto &part:r)if(fwrite(part.timeline.data(),sizeof(Sample),count,fp)!=(size_t)count)return 19;
 if(fclose(fp))return 20;
 printf("COUNTS pace=%llu ptmo=%llu over50=%ld ge50=%ld\\n",pace,ptmo,lat.end()-std::upper_bound(lat.begin(),lat.end(),50.),lat.end()-std::lower_bound(lat.begin(),lat.end(),50.));
 printf("MIXED queues=''')
sub('return (errors||wrong','return (ptmo||errors||wrong')
(p/'eight.mm').write_text(s)
s=(p/'paced.m').read_text()
sub('    qsort(work_ns,', '''    FILE* fp=fopen(getenv("OUTFILE"),"wb");
    if(!fp||fwrite(work_ns,sizeof(uint64_t),frames,fp)!=frames||fwrite(interval_ns,sizeof(uint64_t),frames,fp)!=frames||fclose(fp))return 16;
    qsort(work_ns,''')
sub('return bench_pacing_120hz(dev, 120);','return bench_pacing_120hz(dev, argc==3 ? atoi(argv[2]) : 120);')
sub('    mach_timebase_info_data_t tb;\n    mach_timebase_info(&tb);\n    const uint64_t target_ns', '''    if(!tex || (tex.heap!=nil)!=(getenv("V9MTL_RESOLVE_HEAP")!=NULL))return 18;
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    const uint64_t target_ns''')
(p/'frames.m').write_text(s)
