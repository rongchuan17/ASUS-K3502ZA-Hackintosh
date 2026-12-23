set -eu
for f in colors batch alloc depth pressure storage; do
    clang -O2 -fobjc-arc -framework Foundation -framework Metal -framework IOSurface 工具/$f.m -o 工具/$f
done
for f in paced render; do clang -O2 -fno-objc-arc -framework Foundation -framework Metal 工具/$f.m -o 工具/$f; done
clang++ -std=c++17 -O2 -fobjc-arc -framework Foundation -framework Metal 工具/mixed.mm -o 工具/mixed
