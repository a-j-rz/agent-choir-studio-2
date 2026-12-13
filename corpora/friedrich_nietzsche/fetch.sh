#!/bin/sh
# Acquire Nietzsche's pinned sources from Project Gutenberg's own rsync host (Decisions K14).
# Run by hand, from the repository root:  sh corpora/friedrich_nietzsche/fetch.sh
# A file already present is never overwritten. acquire.py verifies every file against its pin.
set -eu
raw="$(dirname "$0")/data/raw"
mkdir -p "$raw"
for n in 1998 4363 51356 51935 52124 52190 52263 52319; do
  if [ -e "$raw/pg$n.txt" ]; then
    echo "pg$n.txt present, not fetched"
  else
    rsync -v "gutenberg.pglaf.org::gutenberg-epub/$n/pg$n.txt" "$raw/pg$n.txt"
  fi
done
