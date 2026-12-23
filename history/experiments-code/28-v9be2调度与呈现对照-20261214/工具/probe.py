from base import *
for n in [2,4]:
 s=(f/('p104q%d.mm'%n)).read_text()
 def patch(k,r):
  global s
  assert s.count(k)==1,k
  s=s.replace(k,r)
 patch('        double t0 = nowMs();','''        struct Sample {double start, returned, completed;};
        std::vector<Sample> samples((size_t)kBG * burstsPerQueue * burstDepth);
        Sample *data=samples.data();
        double t0 = nowMs();''')
 patch('                            [cb commit];','''                            Sample *rec=data+((size_t)i*burstsPerQueue+r)*burstDepth+b;
                            [cb addCompletedHandler:^(id<MTLCommandBuffer> done){rec->completed=nowMs();}];
                            rec->start=nowMs();
                            [cb commit];
                            rec->returned=nowMs();''')
 patch('        if (errors.load() != 0) return 1;',r'''        const char *path=getenv("V9MTL_STATS_PATH");
        void *drv=dlopen(path?path:"/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
        if (!drv) return 21;
        using U=uint64_t;
        auto pace=(void(*)(U*,U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_v49_stats");
        auto split=(void(*)(U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_stats");
        auto dep=(void(*)(U*,U*))dlsym(drv,"v9mtlinitfix_get_dependency_stats");
        auto tracker=(void(*)(U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_tracking_stats");
        if (!pace || !split || !dep || !tracker) return 22;
        U waits=0,timeouts=0,sw=0,skips=0,handoffs=0,oom=0,sto=0;
        pace(nullptr,nullptr,nullptr,&waits,&timeouts);
        split(nullptr,&sw,nullptr);dep(&skips,&handoffs);tracker(nullptr,nullptr,&oom,&sto);
        printf("DRIVER waits=%llu timeouts=%llu split=%llu skips=%llu handoffs=%llu oom=%llu split_tmo=%llu\n",waits,timeouts,sw,skips,handoffs,oom,sto);
        if (argc!=4) return 23;
        FILE *out=fopen(argv[3],"wx");if(!out)return 24;
        fprintf(out,"queue,idx,start,returned,completed\n");
        int k=0;
        for (auto &m:samples) {
            fprintf(out,"%d,%d,%.6f,%.6f,%.6f\n",k/(burstsPerQueue*burstDepth),k,m.start,m.returned,m.completed);
            ++k;
        }
        if(fclose(out))return 25;
        if (errors.load() != 0) return 1;''')
 dest=tool/('parallel%d.mm'%n)
 dest.write_text(s)
 sp.run(['/usr/bin/clang++','-O2','-std=c++17','-fobjc-arc',dest,'-framework','Foundation','-framework','Metal','-framework','IOKit','-o',dest.with_suffix('')],check=True)
 sp.run([dest.with_suffix(''),'--selftest-counters'],check=True)
