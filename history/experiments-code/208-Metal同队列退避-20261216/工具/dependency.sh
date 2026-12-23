set -eu
cd "$(dirname "$0")/.."
d=证据/new
sed '/^int main(void){/,$d' "$d/queue-candidate.m" > "$d/dependency.m"
cat 工具/dependency.m >> "$d/dependency.m"
for mode in opt san;do
 flags="-O2"
 if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 /usr/bin/clang $flags -Werror -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation "$d/dependency.m" -o "$d/dependency-$mode"
 "$d/dependency-$mode"
done
