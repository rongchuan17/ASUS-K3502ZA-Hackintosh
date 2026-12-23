from pathlib import Path
base=next(Path('..').glob('75-*/display.mm')).parent
s=(base/'display.mm').read_text()
s=s.replace('double tick,start,commit;', 'double tick,start,commit,available,returned,target;std::atomic<double> notified,complete;').replace('static int n;', 'static int n;static char mode;static double cv[1600];')
i=s.index('static CVReturn')
j=s.index(' if(d){')
k=s.index('\n }\n }\n }\n });',j)
q=s[j:k].replace('r->tick=t;', 'r->available=CACurrentMediaTime();r->target=target;r->tick=t;').replace('r->shown=', 'r->notified=CACurrentMediaTime();r->shown=').replace('r->gs=', 'r->complete=CACurrentMediaTime();r->gs=').replace('[b commit];','[b commit];r->returned=CACurrentMediaTime();')
s=s[:i]+'''static void draw(id<CAMetalDrawable> d,double t,double start,double target){
'''+q+'''
 }
}
@interface Driver:NSObject<CAMetalDisplayLinkDelegate>
@end
@implementation Driver
- (void)metalDisplayLink:(CAMetalDisplayLink*)link needsUpdate:(CAMetalDisplayLinkUpdate*)u{
 @autoreleasepool{
 if(!running||n>=1600)return;
 double t=CACurrentMediaTime();
 draw(u.drawable,t,t,u.targetPresentationTimestamp);
 }
}
@end
'''+s[i:j].replace(' ticks++;',' int index=ticks++;if(index<1600)cv[index]=CACurrentMediaTime();if(mode!=\'C\')return 0;')+' draw(d,t,start,0);'+s[k+3:]
s=s.replace(' CVDisplayLinkRef link;',''' mode=toupper(argv[1][0]);
 Driver * __attribute__((objc_precise_lifetime)) driver=[Driver new];
 CAMetalDisplayLink *metal=nil;
 if(mode=='M'){
  metal=[[CAMetalDisplayLink alloc]initWithMetalLayer:layer];
  metal.delegate=driver;metal.preferredFrameRateRange=CAFrameRateRangeMake(120,120,120);
  [metal addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
 }
 CVDisplayLinkRef link;''').replace('spin(argc>1?3.6:1.6);running=false;', 'spin(3.8);running=false;[metal invalidate];')
s=s.replace(' for(int i=0;i<n;i++){',' for(int j=0;j<ticks&&j<1600;j++)fprintf(stderr,"T %.9f\\n",cv[j]);\n for(int i=0;i<n;i++){').replace('%.9f %d\\n",r.tick','%.9f %d %.9f %.9f %.9f %.9f %.9f\\n",r.tick').replace('r.status.load());','r.status.load(),r.available,r.returned,r.target,r.complete.load(),r.notified.load());')
Path('display.mm').write_text(s)
p=(base/'run.py').read_text().replace('name=str(i)+v','name=str(i)+v\n v="B"').replace("'./display','long'","'./display',name[-1]").replace("if v!='I'","if name[-1].isupper()").replace('time.sleep(.35)','time.sleep(.4)')
Path('run.py').write_text(p)
