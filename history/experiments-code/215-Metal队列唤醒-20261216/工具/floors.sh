set -eu
cd "$(dirname "$0")/.."
d=证据/floors
mkdir -p "$d"
cp 候选/source/v9*.m "$d/"
sed 's/__attribute__((constructor))//g; /static inline uint32_t pace_stripe_idx/i\
static unsigned seen;\
static int report_wake(pthread_cond_t *cv){for(unsigned i=0;i<16;i++)if(cv==\&g_pace_stripes[i].cv)seen|=1u<<i;return pthread_cond_broadcast(cv);}\
#define pthread_cond_broadcast report_wake
' 候选/source/queue-candidate.m > "$d/full.m"
cat 工具/floors.m >> "$d/full.m"
for m in opt san;do
 flags="-O2"
 if [ "$m" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 /usr/bin/clang $flags -Werror -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation "$d/full.m" -o "$d/$m"
 "$d/$m" > "$d/$m.log"
 cat "$d/$m.log"
done
