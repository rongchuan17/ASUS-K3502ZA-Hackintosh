from pathlib import Path
s=Path('display.mm').read_text().replace('static std::atomic<bool> pending;', 'static std::atomic<bool> pending;\nstatic std::atomic<int> commits;')
s=s.replace('r->available=CACurrentMediaTime();','r->available=target>0?target:CACurrentMediaTime();').replace('draw(u.drawable,t,t,u.targetPresentationTimestamp);','draw(u.drawable,t,t,0);')
s=s.replace(' draw(d,t,start,0);',''' if(mode=='W'){
  double acquired=CACurrentMediaTime();
  commits++;
  dispatch_async(dispatch_get_main_queue(),^{
   @autoreleasepool{if(n<1600)draw(d,t,start,acquired);}
   commits--;
  });
 }else draw(d,t,start,0);''')
s=s.replace('spin(.25);','spin(.25);if(commits.load())return 12;')
Path('handoff.mm').write_text(s)
s=Path('retry.py').read_text().replace("'./display'","'./handoff'").replace('assert panel.returncode==0',"""assert panel.returncode==0
    assert sum(float(l.split()[5])>0 for l in Path(n+'.panel').read_text().splitlines())>100""")
Path('pair.py').write_text(s)
