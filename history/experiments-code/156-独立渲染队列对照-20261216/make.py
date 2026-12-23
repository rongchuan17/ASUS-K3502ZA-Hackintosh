from pathlib import Path
s=next(Path('..').glob('79-*/display.mm')).read_text()
s=s.replace('static bool running;', '''static std::atomic<bool> running;
static dispatch_queue_t renderer;''').replace("if(mode!='C')","if(mode!='C'&&mode!='W')").replace('dispatch_async(dispatch_get_main_queue(),','dispatch_async(renderer,').replace(' mode=toupper(argv[1][0]);',''' if(argc!=2)return 10;
 mode=toupper(argv[1][0]);
 renderer=mode=='W'?dispatch_queue_create("panel.render",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0)):dispatch_get_main_queue();''').replace('CVDisplayLinkStop(link);spin(.25);',"""CVDisplayLinkStop(link);
 if(mode=='W')dispatch_sync(renderer,^{});
 spin(.25);""")
Path('display.mm').write_text(s)
s=next(Path('..').glob('155-*/test.py')).read_text().replace("glob.glob('../122-*/display')[0],'C'","'./display',n[0].upper()").replace("'./rotate' if n.startswith('r') else ","")
Path('test.py').write_text(s)
