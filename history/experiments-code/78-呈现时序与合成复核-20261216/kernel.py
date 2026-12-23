from pathlib import Path
s=Path('stage.mm').read_text().replace('reached[2]','reached[4]').replace('barrier[2]','barrier[4]').replace('idx<2','idx<4').replace('usleep(400000)','usleep(140000)')
s=s.replace('    if(k!=0){','    if(k==0){[a waitUntilCompleted];stage(2,n);}\n    if(k!=0){')
s=s.replace('    result.errors+=','''    if(k<3)fprintf(stderr,"KT %d %d %llu %llu %llu %llu\\n",j,k,(U)(a.kernelStartTime*1e9),(U)(a.kernelEndTime*1e9),(U)(b.kernelStartTime*1e9),(U)(b.kernelEndTime*1e9));
    if(k==0)stage(3,n);
    result.errors+=''')
Path('kernel.mm').write_text(s)
p=Path('stage_run.py').read_text()
p=p[:p.index(' exe=')]+""" exe='./kernel'
"""+p[p.index(' args='):]
Path('kernel_run.py').write_text(p)
