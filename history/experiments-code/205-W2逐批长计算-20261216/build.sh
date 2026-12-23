set -eu
sed -e '/if(getchar()/d' -e 's/usleep(100000);/if(getchar()!=103)return 15;/' long.mm | sed 's/!=x27gx27/!=103/' > paced.mm
grep 'getchar' paced.mm
/usr/bin/clang++ -fobjc-arc -std=c++17 -O2 -framework Metal -framework Foundation paced.mm -o paced
