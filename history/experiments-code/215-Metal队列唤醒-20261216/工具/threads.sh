set -eu
cd "$(dirname "$0")/.."
for v in base new; do
 src=候选/source
 if [ "$v" = base ];then src=$(echo ../67-*/候选/source);fi
 d=证据/threads-$v; mkdir -p "$d"
 cp "$src"/v9*.m "$d/"
 sed 's/__attribute__((constructor))//g; /static void pace_multi_queue_inflight(/i\
static _Thread_local unsigned tid; static unsigned wake[8];\
static int count_return(pthread_cond_t *cv,pthread_mutex_t *mtx,const struct timespec *d){int r=pthread_cond_timedwait_relative_np(cv,mtx,d);wake[tid]++;return r;}\
#define pthread_cond_timedwait_relative_np count_return
 ' "$src"/queue-candidate.m > "$d/full.m"
 cat 工具/threads.m >> "$d/full.m"
 for m in opt san;do
 flags="-O2"
 if [ "$m" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 /usr/bin/clang $flags -Werror -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation "$d/full.m" -o "$d/$m"
 "$d/$m" > "$d/$m.log"
 tail -1 "$d/$m.log"
 done
done
