from pathlib import Path
s=next(Path('..').glob('162-*/handoff.mm')).read_text()
s=s.replace('static int n;', 'static dispatch_group_t jobs;static double entered[1600];static int n;')
s=s.replace('if(index<1600)cv[index]=CACurrentMediaTime();','''if(index<1600){
 cv[index]=CACurrentMediaTime();
 dispatch_group_async(jobs,dispatch_get_main_queue(),^{ entered[index]=CACurrentMediaTime(); });
}''').replace('dispatch_async(renderer,','dispatch_group_async(jobs,renderer,').replace('dispatch_async(dispatch_get_main_queue(),','dispatch_group_async(jobs,dispatch_get_main_queue(),')
s=s.replace(' mode=toupper',' jobs=dispatch_group_create();\n mode=toupper')
s=s.replace(" if(mode=='W')dispatch_sync(renderer,^{});",''' double until=CACurrentMediaTime()+1;
 while(dispatch_group_wait(jobs,DISPATCH_TIME_NOW)){
  if(CACurrentMediaTime()>until)return 13;
  spin(.005);
 }''').replace('T %.9f\\n",cv[j]', 'T %.9f %.9f\\n",cv[j],entered[j]')
s=s.replace('if(n<1600)draw(d,t,start,acquired);','if(n<1600)draw(d,t,start,acquired);')
Path('handoff.mm').write_text(s)
