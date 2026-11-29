#!/bin/sh
# Acquire Plato's pinned sources from Project Gutenberg's own rsync host (Decisions K14).
# Run by hand, from the repository root:  sh corpora/plato/fetch.sh
# A file already present is never overwritten. acquire.py verifies every file against its pin.
set -eu
raw="$(dirname "$0")/data/raw"
mkdir -p "$raw"
for n in 55201 76464 1600 1636; do
  if [ -e "$raw/pg$n.txt" ]; then
    echo "pg$n.txt present, not fetched"
  else
    rsync -v "gutenberg.pglaf.org::gutenberg-epub/$n/pg$n.txt" "$raw/pg$n.txt"
  fi
done
