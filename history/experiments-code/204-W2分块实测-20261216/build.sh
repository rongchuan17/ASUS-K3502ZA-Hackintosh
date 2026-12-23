set -eu
sed -e 's/tex\[j\]=\[dev/td.height=j?128:2048;tex[j]=[dev/' -e 's/out\[128\*128\]/out[128*2048]/' -e 's/0,0,128,128/0,0,128,(j?128:2048)/g' -e 's/128\*k\/parts/2048*k\/parts/' -e 's/128,128\/parts/128,2048\/parts/' -e 's/,out,sizeof(out)/,out,(j?16384:262144)*sizeof(unsigned)/g' -e 's/pos<16384;pos+=113/pos<(j?16384:262144);pos+=(j?113:1807)/' tiles.mm > long.mm
/usr/bin/clang++ -fobjc-arc -std=c++17 -O2 -framework Metal -framework Foundation long.mm -o long
sed 's|\./tiles|./long|' staged.py > longer.py
