set -eu
cd "$(dirname "$0")/.."
v=$1
if [ "$v" = base ];then src=$(echo ../67-*/候选/source);else src=候选/source;fi
d=证据/cross-$v
mkdir -p "$d"
for f in "$src"/*.m; do sed 's/__attribute__((constructor))//g' "$f" > "$d/$(basename "$f")";done
cat 工具/cross.m >> "$d/queue-candidate.m"
for mode in opt san;do
 flags="-O2"
 if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 /usr/bin/clang $flags -Werror -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation "$d/queue-candidate.m" -o "$d/$mode"
 "$d/$mode" > "$d/$mode.log"
done
