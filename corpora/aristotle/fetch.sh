#!/bin/sh
# Acquire Aristotle's candidate sources from Project Gutenberg's own rsync host (Decisions K14).
# Run by hand, from the repository root:  sh corpora/aristotle/fetch.sh
# A file already present is never overwritten. acquire.py will verify every file against its pin.
set -eu
raw="$(dirname "$0")/data/raw"
mkdir -p "$raw"
for n in 6762 6763 8438 59058; do
  if [ -e "$raw/pg$n.txt" ]; then
    echo "pg$n.txt present, not fetched"
  else
    rsync -v "gutenberg.pglaf.org::gutenberg-epub/$n/pg$n.txt" "$raw/pg$n.txt"
  fi
done
