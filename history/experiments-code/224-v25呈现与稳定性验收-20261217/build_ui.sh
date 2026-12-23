set -eu
/usr/bin/python3 -B make_ui.py
/usr/bin/clang++ -std=c++17 -O2 -fobjc-arc -Wall -Wextra -Wno-deprecated-declarations -Werror ui.mm -framework Cocoa -framework QuartzCore -framework Metal -framework CoreVideo -o ui
