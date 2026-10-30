#!/bin/bash
# PT-033 probe: the linked-references block of the gate-checks.sh given as $1, run in a throwaway repository on
# the three cases of PLR-20261028-01: a relative reference (`../chadkit/work/PT-006.md` from docs/), a
# reference-style link (`[scripts/x.sh][x]`), and the check's python crashing. A control line names a file
# in backticks without a link.
set -uo pipefail  # as the gate script does, so a pipeline fails when the python does
SCRIPT=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
T=$(mktemp -d); cd "$T" || exit 1
git init -q && git config user.email probe@example.invalid && git config user.name probe
mkdir -p scripts chadkit/work docs
echo x > scripts/x.sh; echo y > chadkit/work/PT-006.md; printf '# A\n\n[x]: scripts/x.sh\n' > docs/a.md
git add -A && git commit -qm base
printf '%s\n' 'see ../chadkit/work/PT-006.md for the run.' 'the fix is in [scripts/x.sh][x]' \
               'and `scripts/x.sh` is the control' >> docs/a.md
awk '/^unlinked=\$\(/{f=1} f{print} f && /^'"'"' \| sort -u\)/{exit}' "$SCRIPT" > block.sh
echo "block: $(wc -l < block.sh) lines from $1"
since=HEAD
echo "== the three added lines"; status=0; source ./block.sh
echo "reported:"
if [ -n "$unlinked" ]; then printf "%s\n" "$unlinked" | sed "s/^/  /"; else echo "  (nothing)"; fi
echo "status: $status"
echo "== the python crashes (a python3 shim that exits 2)"
mkdir shim && printf '#!/bin/sh\necho "python3: boom" >&2\nexit 2\n' > shim/python3 && chmod +x shim/python3
status=0; PATH="$T/shim:$PATH" source ./block.sh
echo "reported: '${unlinked}'"; echo "status: $status"
rm -rf "$T"
