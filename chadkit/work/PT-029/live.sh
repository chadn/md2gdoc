#!/bin/bash
# PT-029 live run against the PT-028 Doc, which still holds two pending suggestions (a deletion and a style change).
# `init --doc` refuses such a Doc, so setup.py writes the file and its state file from the Doc's export by hand,
# then a local change is pushed: expected exit 3, refused_suggestions, the Doc untouched.
set -u
cd "$(dirname "$0")" || exit 1
MD=/Users/chad/src/md2gdoc/md2gdoc.py
run() { echo; echo "\$ md2gdoc $*"; uv run --script $MD "$@" 2>&1 | grep -v "^Installed"; echo "exit ${PIPESTATUS[0]}"; }
echo "\$ setup.py"; uv run --script setup.py 2>&1 | grep -v "^Installed"
printf '%s\n' '- [ ] T-900 added locally for PT-029' >> live.md
run push live.md --dry-run
run push live.md
run push live.md --json
run status live.md
echo; echo "\$ setup.py check"; uv run --script setup.py check 2>&1 | grep -v "^Installed"
