from pathlib import Path
def read(p):return next(Path('..').glob(p)).read_text()
s=read('140-*/probe.mm').replace('i<16','i<19').replace('int N=sizes[i%4];int mode=N;', '''int N=32;
  constexpr int seq[]={0,1,2,1,2,0,2,0,1,2,1,0,1,0,2,0,2,1};
  int mode=i?seq[atoi(argv[1])?18-i:i-1]:0;''')
s=s.replace('for(int j=0;j<N;j++){ts[j]=now();[cb[j] commit];}ts[N]=now();','''int order[64];
  for(int k=0;k<N;k++){
   int j=mode==0?k:mode==1?(k+split)%N:k/2+(k%2)*split;
   order[j]=k;
   ts[k]=now();[cb[j] commit];
  }ts[N]=now();''').replace('ts[j],ts[j+1]','ts[order[j]],ts[order[j]+1]').replace('int main(int argc,char **argv){','int main(int argc,char **argv){if(argc!=2)return 1;')
Path('probe.mm').write_text(s)
s=read('136-*/mix.py').replace("[glob.glob('../122-*/batch24')[0]]","['./probe',str(mode)]").replace('==24,p.returncode','==608,p.returncode')
Path('run.py').write_text(s)
