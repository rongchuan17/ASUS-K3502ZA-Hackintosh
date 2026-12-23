from activity import *
out=Path('slices');out.mkdir(exist_ok=True)
for l in open('trial/d.txt'):
 i,m,enc,a,ret,rend,b,*_=map(int,l.split())
 data=Path('trial/d%d.bin'%i).read_bytes();assert len(data)==163872*3
 h,j,k=[struct.unpack_from('<I',data,n*163872+12)[0] for n in range(3)]
 assert 0<j-h<4096
 p=out/(str(i)+'.bin');p.write_bytes(data[163872:327744])
 r=records(p)
 assert min(r)<=h and max(r)==j and r[h][2]<=a
 print(i,j-h,k-j,len(r),round((r[j][2]-b)/1000))
