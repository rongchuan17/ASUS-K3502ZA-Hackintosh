from pathlib import Path
s=next(Path('..').glob('175-*/front.mm')).read_text()
s=s.replace('frames=96','frames=144').replace('n<132','n<180')
s=s[:s.index('static void draw')]+'''
static dispatch_queue_t worker;
static const char *order;
static double beginWork[1600],endWork[1600],getTime[1600];
static void draw(double t,double start){
 int i=n,k=i-24;
 char method=k>=0 && k<frames ? order[k/48] : 'S';
 __block id<MTLCommandBuffer> b=nil;
 auto encode=^{
   @autoreleasepool{
    beginWork[i]=CACurrentMediaTime();
    b=[queue commandBuffer];assert(b);
    workload(b,k);
    endWork[i]=CACurrentMediaTime();
   }
 };
 dispatch_group_t group=nil;
 if(method=='P'){
   group=dispatch_group_create();
   dispatch_group_async(group,worker,encode);
 }else if(method=='E')encode();
 getTime[i]=CACurrentMediaTime();
 id<CAMetalDrawable> d=[layer nextDrawable];
 double got=CACurrentMediaTime();
 if(group)assert(dispatch_group_wait(group,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC))==0);
 assert(d);
 if(method=='S')encode();
 assert(b);
 Row *r=&rows[n++];r->available=got;r->tick=t;r->start=start;
'''+s[s.index(' auto p=[MTLRenderPass'):s.index(' id<MTLCommandBuffer> b=[queue commandBuffer];')]+s[s.index(' [[b renderCommand'):s.index(' if(n==40)')]+'''
}
'''+s[s.index('static CVReturn step'):s.index(" if(running&&(mode=='W'")]+'''
 if(running&&n<1600)draw(t,CACurrentMediaTime());
 }
 });
 return 0;
}
'''+s[s.index('static void spin'):]
s=s[:s.index(' renderer=')]+'''
 renderer=dispatch_get_main_queue();
 order=getenv("ORDER");assert(order&&strlen(order)==3);
 worker=dispatch_queue_create("foreground.encode",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0));
'''+s[s.index(' CVDisplayLinkRef link;'):]
s=s.replace('[metal invalidate];','').replace('r.notified.load());','r.notified.load(),beginWork[i],endWork[i],getTime[i]);').replace('%.9f\\n",r.tick','%.9f %.9f %.9f %.9f\\n",r.tick')
Path('front.mm').write_text(s)
