static void request(unsigned index,unsigned type,unsigned queued) {
    put(m.machine,0x90,index);put(m.machine,0x94,type);put(m.machine,0x600+4*31,queued);
}
static void forceCases(){
    unsigned reused=0,forced=0;
    for(unsigned i=0;i<64;i++)for(unsigned t=0;t<6;t++)for(unsigned q=0;q<6;q++){
        seed();request(i,t,q);
        const bool allow=!FIX || (i==31 && t==2 && q==2);
        bool got=run();assert(got==allow);
        reused+=got;
        if(i==31&&t==4)forced+=got;
        if(!got)assert(!proofs[7].misses && natives==3);
    }
    printf("PASS version=%d request triples=2304 reused=%u type4_reused=%u/6\n",FIX?4:2,reused,forced);
    seed(); request(31,4,0);
    if(FIX){
        assert(!run(2)); // Native can now deliver a real channel in this branch.
        assert(!proofs[7].misses && natives==3);
        request(31,2,2);assert(!run());
        seed();put(m.machine,0x98,0ULL);assert(!run());
        init();reset();delay=100;request(31,4,0);assert(!run()&&!run());
        request(31,2,2);assert(!run()&&!run()&&run());
        seed();unsigned base=reads;assert(run());unsigned path=reads-base;
        for(unsigned i=1;i<=path;i++){
            seed();failAt=reads+i;
            assert(!run());assert(natives==3 && !proofs[7].misses);
        }
        for(unsigned i=1;i<=path;i++){
            seed();upgradeAt=reads+i;assert(!run());
        }
        init();reset();delay=100;assert(!run());changeInside=true;
        assert(!run()&&!proofs[7].misses);changeInside=false;request(31,2,2);
        assert(!run()&&!run()&&run());
        printf("PASS native nonnull, proof reset, null table, request upgrade during native, %u read faults and %u queued upgrades\n",path,path);
    }else assert(run());
    assert(m.done[31]==662 && !notifies);
}
