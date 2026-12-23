from pathlib import Path
s=Path('pairs.mm').read_text().replace('auto ui=[dev newCommandQueue];','auto ui=[dev newCommandQueue];auto q2=[dev newCommandQueue];').replace('||!ui','||!q2||!ui').replace('i<26','i<30').replace('bool split=(i%4<2);','''static const unsigned modes[]={0,1,2,2,1,0};
  unsigned split=modes[i%6];''').replace('split?[q commandBuffer]:first','split==2?[q2 commandBuffer]:split?[q commandBuffer]:first').replace('auto m=now();','usleep(1000);auto m=now();')
Path('late.mm').write_text(s)
s=Path('run.py').read_text().replace("['./pairs']","['./late']").replace('==26','==30').replace('range(90)','range(120)').replace('temps.append(temp())','temps.append(temp());print(temps[-1],flush=True)')
Path('late_run.py').write_text(s)
s=Path('stats.py').read_text().replace('(0,1):','(0,1,2):').replace('data[2:]','data[6:]')
Path('late_stats.py').write_text(s)
