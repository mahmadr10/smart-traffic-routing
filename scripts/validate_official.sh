#!/usr/bin/env bash
# Runs the official ROADEF 2026 checker on every solution in results/solutions.
# The checker is built once inside a Debian container (g++ 12), from the checker sources shipped with
# the dataset and the networktools library, exactly as described in checker/README.md.
#
# usage: scripts/validate_official.sh <dataset folder> [solutions folder]
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
DATASET="${1:?give the challenge folder that contains setA/ and checker/}"
SOLS="${2:-$HERE/results/solutions}"
BUILD="$HERE/build/checker"
IMAGE="node:22-bookworm"

mkdir -p "$BUILD"
if [ ! -x "$BUILD/checker_linux" ]; then
  [ -d "$BUILD/networktools" ] || git clone --depth 1 \
    https://gitlab.com/Orange-OpenSource/network-optimization-tools/networktools.git "$BUILD/networktools"
  cp "$DATASET"/checker/src/*.h "$DATASET"/checker/src/*.hpp "$DATASET"/checker/src/main.cpp "$BUILD/"
  MSYS_NO_PATHCONV=1 docker run --rm -v "$BUILD:/b" -w /b "$IMAGE" bash -c \
    "g++ -O3 -std=c++20 -DNDEBUG -DLANG_EN -o checker_linux main.cpp -I/b/networktools/networktools -static -s"
fi

OUT="$HERE/results/official_checker.jsonl"
: > "$OUT"
MSYS_NO_PATHCONV=1 docker run --rm -v "$BUILD:/b:ro" -v "$DATASET/setA:/data:ro" -v "$SOLS:/sol:ro" "$IMAGE" bash -c '
for f in /sol/*-srpaths.json; do
  name=$(basename "$f" -srpaths.json)
  res=$(/b/checker_linux --net /data/$name-net.json --tm /data/$name-tm.json \
        --scenario /data/$name-scenario.json --srpaths "$f" --max-decimal-places 6)
  echo "{\"instance\":\"$name\",\"result\":$res}"
done' | sed 's/Infinity/1e308/g' > "$OUT"
echo "wrote $OUT ($(wc -l < "$OUT") instances)"
