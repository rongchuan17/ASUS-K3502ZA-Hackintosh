set -eu
/usr/bin/clang++ -std=c++17 -O2 -fobjc-arc -Wall -Wextra -Wno-deprecated-declarations -Werror present.mm -framework Cocoa -framework QuartzCore -framework Metal -framework CoreVideo -o present
