from pathlib import Path
s=next(Path('..').glob('177-*/front.mm')).read_text()
s=s.replace('static dispatch_queue_t worker;', '''static dispatch_queue_t worker,display;
static bool busy;
static double deferred;
static void schedule(double t);''')
a=s.index(' dispatch_group_t group=nil;');b=s.index(' assert(b);\n Row',a)
s=s[:a]+'''
 __block id<CAMetalDrawable> d=nil;
 __block double got=0;
 auto acquire=^{
  @autoreleasepool{
   getTime[i]=CACurrentMediaTime();
   d=[layer nextDrawable];assert(d);
   got=CACurrentMediaTime();
  }
 };
 auto finish=^{
 @autoreleasepool{
'''+s[b:]
s=s.replace(' Row *r=&rows[n++];',' Row *r=&rows[i];')
a=s.index('\n}',s.index('r->returned='));b=s.index('static CVReturn',a)
s=s[:a]+'''
 }
 };
 auto done=^{
  assert(i==n);++n;busy=false;
  double next=deferred;deferred=0;
  dispatch_group_leave(jobs);
  if(next && running && n<180)schedule(next);
 };
 dispatch_group_enter(jobs);
 if(method=='S'){
  acquire();encode();finish();done();
 }else{
  auto group=dispatch_group_create();
  if(method=='A'){
   dispatch_group_async(group,worker,encode);
   dispatch_group_async(group,display,acquire);
  }else{
   assert(method=='D');
   dispatch_group_async(group,display,^{acquire();encode();});
  }
  dispatch_group_notify(group,display,^{
   finish();
   dispatch_async(dispatch_get_main_queue(),done);
  });
 }
}
static void schedule(double t){
 if(busy){if(!deferred)deferred=t;return;}
 busy=true;draw(t,CACurrentMediaTime());
}
'''+s[b:]
s=s.replace('if(running&&n<1600)draw(t,CACurrentMediaTime());','if(running&&n<180)schedule(t);')
s=s.replace(' CVDisplayLinkRef link;', ''' display=dispatch_queue_create("foreground.present",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0));
 CVDisplayLinkRef link;''')
Path('front.mm').write_text(s)
