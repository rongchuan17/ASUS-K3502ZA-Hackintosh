set -eu
/usr/bin/python3 -B extract.py
clang++ -std=c++17 -O2 model.cpp -o model
./model
clang++ -std=c++17 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all model.cpp -o model-san
./model-san
