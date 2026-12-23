set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
for f in 工具/{test_v9bf,edges}.cpp; do
    for opts in '-O2' '-O1 -fsanitize=address,undefined -fno-sanitize-recover=all'; do
        echo "$f $opts"
        clang++ -std=c++17 $opts -I 候选/kernel-v9bf3/source "$f" -o "$tmp/test"
        "$tmp/test"
    done
done
/usr/bin/python3 工具/k3.py
