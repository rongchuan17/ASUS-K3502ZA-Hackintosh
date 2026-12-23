#!/bin/bash
set -eu
cd "$(dirname "$0")"
clang -O2 -fobjc-arc -Wall -framework Foundation -framework CoreGraphics -framework IOKit meter.m -o meter
clang -O2 -fobjc-arc -Wall -framework AppKit -framework CoreGraphics foreground.m -o foreground
clang -O2 -fobjc-arc -Wall -framework AppKit focus.m -o focus
