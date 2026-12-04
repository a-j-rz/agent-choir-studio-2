#!/bin/sh
# Acquire William Shakespeare's pinned sources from Project Gutenberg's own rsync host (Decisions K14).
# Run by hand, from the repository root:  sh corpora/william_shakespeare/fetch.sh
# A file already present is never overwritten. acquire.py verifies every file against its pin.
set -eu
raw="$(dirname "$0")/data/raw"
mkdir -p "$raw"
for n in 1041 1503 1513 1521 1522 1524 1530 1531 1532 1533 1540; do
  if [ -e "$raw/pg$n.txt" ]; then
    echo "pg$n.txt present, not fetched"
  else
    rsync -v "gutenberg.pglaf.org::gutenberg-epub/$n/pg$n.txt" "$raw/pg$n.txt"
  fi
done
