from pathlib import Path
p=Path('queues.c')
s=p.read_text().replace('#include <stdio.h>','#include <stdio.h>\n#include <poll.h>').replace('dur>90','dur>360').replace(' while(clockns()-start',' int fast=0;struct pollfd cmd={STDIN_FILENO,POLLIN,0};\n while(clockns()-start').replace('  if(clockns()>=next)','''  if(poll(&cmd,1,0)>0){
   char ch;if(read(0,&ch,1)!=1||ch=='q')break;
   fast=1;next=0;
  }
  if(clockns()>=next)''').replace('+250000000','+(fast?30000000:90000000)').replace('25000000ull','(fast?8000000ull:40000000ull)').replace('usleep(1800)','usleep(fast?1800:11000)')
p.write_text(s)
p=Path('watch.py')
s=p.read_text().replace(' with (out/', ''' backlog=collections.deque(maxlen=3)
 base=decode3.decode(blob(fields[0]))['calls'][1]
 proc=subprocess.Popen(["./queues","320"],stdin=subprocess.PIPE,stdout=open(tag+".queues","xb"))
 with (out/''',1).replace('a!=last or t-start>150','a!=last or t-start>300 or (t>=nextq and decode3.decode(blob(fields[0]))["calls"][1]!=base)').replace('proc=subprocess.Popen(["./queues","18"],stdout=open(tag+".queues","xb"));trigger=t;', '''proc.stdin.write(b'f');proc.stdin.flush()
    for path,buf in backlog:path.write_bytes(buf)
    trigger=t;''').replace("if not (out/f'{ns}.bin').exists():","if ns!=prevq:").replace('if trigger or not prevq:', 'if trigger:').replace('      prevq=ns','      else:backlog.append((out/f"{ns}.bin",b"".join(data)))\n      prevq=ns').replace(' assert proc.wait',' proc.stdin.write(b"q");proc.stdin.close()\n assert proc.wait')
p.write_text(s)
