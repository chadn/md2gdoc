#!/usr/bin/env bash
#
# DOES:      Runs the QA gate's checks (chadkit/workflows/qa-gate.md, Checks) over the
#            changes about to land: `chadkit validate`; `chadkit doctor`, failing on any
#            health note except a task waiting on a human and an already-landed commit
#            with no QA-Gate trailer; `chadkit language check` on the changed Markdown
#            (printed, never failing); the script's tests (tests/test_*.py) when the
#            change touches a .py file or tests/, tests/test_content.py among them, every recorded edit run on
#            the model and failing on a loss of content against tests/test-misses.md and its list
#            tests/roundtrip/missed.json (PT-064); every .py file parses on the oldest Python pyproject.toml
#            supports, by pythonX.Y or one uv has installed, skipped where neither is (PT-090); over added lines in
#            .md, .py and .sh
#            files, no line past 120 characters (table rows, URLs, the log, the task
#            lines and the evidence folders under chadkit/work/ excepted) and no em dash;
#            and linked references: an added line of a .md file that names a tracked
#            file or folder, in backticks or not, links to it (the log, the task lines,
#            fenced blocks, the evidence folders and a file's own name excepted); and
#            evidence citations: every fixture docs/features.md or docs/similar.md cites exists under
#            tests/fixtures/ and each tested row of the features converter table cites a fixture pair. In the
#            long-lines, em-dash and linked-references checks, every line of an untracked .md, .py or .sh file
#            that git does not ignore is an added line, with no `git add -N` first (PT-050). A check
#            that cannot run fails the script (PT-033, PT-038). Prints the session id the t_qa record and the
#            Session: trailer carry. After doctor, the local copy of shared workflows: user-ck's copy script
#            in check mode over chadkit/workflows/user-ck/, its roles/ folder included, and .claude/agents/ (the
#            two reviewers, the builder and the documenter) when the user-ck checkout is
#            present (the user config's known install whose path ends in /user-ck, else ~/src/user-ck),
#            "skipped" when it is not, and a checkout without the script fails the gate; the two copy folders
#            are left out of the language check and exempt from the long-lines, em-dash and linked-references
#            checks, since the copied text is another repository's and is never edited by hand (PT-043).
# REQUIRES:  git, python3. The chadkit CLI for validate, doctor, the language check and the copy check; without
#            it, a contributor's run, those four print skipped, the other checks still judge the change, and the
#            run says so at its end (PT-043). Model version: AGENTS.md names the ChadKit model at the version
#            chadkit/config.yaml names, so an upgrade that moves one and not the other fails here (PT-043).
#            Run from anywhere inside the repository.
# CHANGES:   Nothing. Reads the tree and the git index only.
#
# EXAMPLE RUN:
#
#   scripts/gate-checks.sh            # changes since main: commits, index, working tree, untracked
#   scripts/gate-checks.sh HEAD~1     # changes since that commit instead of main
#
# EXIT CODE: 0 all checks passed; 1 a check failed.

set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

since=${1:-main}
status=0
git rev-parse --verify --quiet "$since^{commit}" >/dev/null \
    || { echo "gate: $since is not a commit or branch"; exit 1; }

run() {
    echo "== $*"
    "$@" || { echo "gate: failed: $*"; status=1; }
}

echo "== session ${CLAUDE_CODE_SESSION_ID:-unset (not a Claude Code session)}"

# Changed files: commits since $since, plus the index, plus the working tree, plus untracked.
changed=$( { git diff --name-only "$since"...HEAD 2>/dev/null || git diff --name-only "$since" HEAD;
             git diff --name-only --cached; git diff --name-only;
             git ls-files --others --exclude-standard; } | sort -u | grep -v '^$' )

# The chadkit CLI reads the records; a contributor's clone need not have it (AGENTS.md), so without it the four
# checks that need it print skipped and say so, and the maintainer's gate at merge runs them.
if command -v chadkit >/dev/null 2>&1; then cli=1; else
    cli=0
    echo "== chadkit CLI: not installed; validate, doctor, the language check and the copy check are skipped"
fi

if [ "$cli" = 1 ]; then
    run chadkit validate

    echo "== chadkit doctor"
    chadkit doctor
    notes=$(chadkit --json doctor | python3 -c '
import json, sys
notes = [n for n in json.load(sys.stdin)["data"]["notes"]
         if n["check"] not in ("waiting", "qa-gate-trailer")]
print(len(notes))')
    if [ -z "$notes" ]; then
        echo "gate: could not read doctor's JSON output"
        status=1
    elif [ "$notes" != "0" ]; then
        echo "gate: doctor has $notes health note(s) to resolve or record before landing"
        status=1
    fi
fi

# Local copy of shared workflows: the shared gate files under chadkit/workflows/user-ck/, the files of its
# roles/ folder and the agent definitions under .claude/agents/ (the two reviewers, the builder and the
# documenter) are written by user-ck's copy script from the commit each workflow's `from`
# resolves to and checked back by it here, so a hand edit, an untaken shared change or an orphan fails the gate.
# user-ck is the user config's known install whose path ends in /user-ck, else ~/src/user-ck; without it, skipped
# and said. The two folders are `workflows.qa-gate.local` in chadkit/config.yaml, written into this script's
# exemptions below as well, since reading the mapping needs the CLI a contributor's run lacks; a change to the
# mapping edits both. Each exemption matches a folder's prefix, so the roles/ folder under the first is covered.
userck=$( python3 -c '
import os, re, sys
cfg = os.path.expanduser("~/.config/chadkit/config.yaml")
found = ""
if os.path.exists(cfg):
    for line in open(cfg, encoding="utf-8"):
        m = re.match(r"\s*-\s*path:\s*[\x27\"]?([^\x27\"#]*?/user-ck)/?[\x27\"]?\s*(#.*)?$", line)
        if m:
            found = os.path.expanduser(m.group(1)); break
if not found and os.path.isdir(os.path.expanduser("~/src/user-ck")):
    found = os.path.expanduser("~/src/user-ck")
print(found)' )
copy="$userck/user-claude/scripts/copy-shared-workflows.sh"
skipped=0
if [ "$cli" = 0 ]; then
    echo "== local copy of shared workflows: skipped (the copy script needs the chadkit CLI)"
    skipped=1
elif [ -n "$userck" ] && [ -x "$copy" ]; then
    run "$copy" --check .
elif [ -n "$userck" ]; then
    echo "== local copy of shared workflows: $copy is missing (the gate fails)"
    status=1
else
    echo "== local copy of shared workflows: skipped (no user-ck checkout; the maintainer's gate checks the copies)"
    skipped=1
fi

md=$(printf '%s\n' "$changed" | grep '\.md$' | grep -vE '^(chadkit/workflows/user-ck|\.claude/agents)/' \
    | while read -r f; do [ -f "$f" ] && echo "$f"; done)
if [ "$cli" = 0 ]; then
    echo "== chadkit language check: skipped (no chadkit CLI)"
elif [ -n "$md" ]; then
    echo "== chadkit language check (changed prose; warnings never fail)"
    # shellcheck disable=SC2086
    chadkit language check $md
else
    echo "== chadkit language check: no changed Markdown"
fi

if printf '%s\n' "$changed" | grep -qE '\.py$|^tests/'; then
    if ls tests/test_*.py >/dev/null 2>&1; then
        # each test file in a process of its own, six at a time: the files share no state, and the whole suite
        # takes the time of its slowest file, about half of a run one test at a time (PT-066, 2026-12-17)
        echo "== tests: each file under tests/ in its own process, six at a time"
        tdir=$(mktemp -d)
        find tests -maxdepth 1 -name 'test_*.py' -exec basename {} .py \; | sort | xargs -P 6 -I{} /bin/bash -c \
            'python3 -m unittest discover -s tests -p "{}.py" > "$0/{}.txt" 2>&1; echo $? > "$0/{}.exit"' "$tdir"
        for f in "$tdir"/*.exit; do
            name=$(basename "$f" .exit)
            if [ "$(cat "$f")" = 0 ]; then
                echo "$name: $(grep -E '^(Ran|OK)' "$tdir/$name.txt" | tr '\n' ' ')"
            else
                cat "$tdir/$name.txt"
                echo "gate: failed: tests/$name.py"
                status=1
            fi
        done
        rm -rf "$tdir"
    else
        echo "== tests: none yet under tests/ (a .py or fixture change would run them)"
    fi
else
    echo "== tests: not due (no .py or fixture change)"
fi

# The oldest Python md2gdoc supports, requires-python in pyproject.toml: every .py file git tracks or does not ignore
# parses on it, so syntax only a newer Python allows fails here, not first on GitHub (PT-090: 0.2.0 held 3.12's
# f-strings where 3.11 was named). The interpreter is pythonX.Y on the PATH, else one uv has installed, never
# downloaded; skipped and said where neither gives one. A check that cannot run fails the gate.
oldest=$(sed -n 's/^requires-python = ">=\([0-9]*\.[0-9]*\)".*/\1/p' pyproject.toml)
if [ -z "$oldest" ]; then
    echo "== oldest Python: pyproject.toml names no requires-python \">=X.Y\" (the gate fails)"; status=1
else
    pyold=$(command -v "python$oldest" || { command -v uv >/dev/null 2>&1 \
        && uv python find --no-project --no-python-downloads "$oldest" 2>/dev/null; })
    if [ -z "$pyold" ]; then
        echo "== Python $oldest parse: skipped (no python$oldest on the PATH, and uv has none installed)"
        skipped=1
    else
        echo "== Python $oldest parse: every .py file, by $("$pyold" --version 2>&1)"
        git ls-files -z --cached --others --exclude-standard -- '*.py' | xargs -0 "$pyold" -W ignore -c '
import ast, os, sys
files = [f for f in sys.argv[1:] if os.path.isfile(f) and not os.path.islink(f)]
def fails(f):
    try:
        ast.parse(open(f, "rb").read(), f)
    except SyntaxError as e:
        print(f"{f}:{e.lineno}: {e.msg}")
        return True
    return False
sys.exit(1 if [f for f in files if fails(f)] else 0)' \
            || { echo "gate: failed: a .py file does not parse on Python $oldest"; status=1; }
    fi
fi

# Lines past 120 characters, in what a person reads or edits: added lines only, so old text is not judged; a
# table row, a URL, the log, the task lines, a work folder's evidence files and a fixture's export (both kept
# byte for byte) and the local copy of shared workflows (another repository's text) are exempt. Every line of an
# untracked file is an added line (added(), below). awk's length() counts bytes on macOS,
# so under LC_ALL=C the UTF-8 continuation bytes are dropped first to count characters. A pipeline that cannot run
# fails the script instead of passing it silently (PT-038, as the linked-references check since PT-033); `ran` is
# the flag each check's guard clears, so a check that did not run prints no verdict of its own.
#
# added() prints the diff the three checks read: the changes since $since, then each untracked .md, .py or .sh file
# that git does not ignore as a diff from /dev/null, so every one of its lines is an added line under the same
# `+++ b/<path>` header (PT-050). A file in the index, staged or marked with `git add -N`, is in the first diff
# only, so it is judged once. git's exit status 1 for the second diff means "differs"; any other, as for a file
# that cannot be read, fails the check and names the file. A binary file's diff carries no lines to judge.
# core.quotePath=false keeps a path's non-ASCII characters as they are, and the parsers drop the tab git writes
# after a path with a space in it, so such a file is judged under its own name; a name git quotes even so, one
# holding a double quote, a backslash or a control character, fails the check and is named. The two prefixes are
# set, since a git config may drop them, and an untracked symbolic link is passed over. Every `+` line inside a
# hunk is an added line, one whose own text opens with a plus sign included. An untracked file that is not meant
# to land fails the gate like any other: ignore it (.gitignore, .git/info/exclude) or remove it first.
# sort runs under LC_ALL=C in the two awk checks, since a line that is not UTF-8 stops it otherwise.
added() {
    local odd
    odd=$( { git diff --name-only -z "$since"; git ls-files -z --others --exclude-standard; } 2>/dev/null \
        | tr '\0' '\n' | grep -E '\.(md|py|sh)$' | LC_ALL=C grep -e '["\]' -e '[[:cntrl:]]' )
    [ -z "$odd" ] || { echo "gate: git quotes this file name, so its lines cannot be judged: $odd" >&2; return 2; }
    git -c core.quotePath=false diff -U0 --src-prefix=a/ --dst-prefix=b/ "$since" 2>/dev/null || return 2
    git ls-files -z --others --exclude-standard | while IFS= read -r -d '' f; do
        case $f in *.md|*.py|*.sh) ;; *) continue ;; esac
        [ -f "$f" ] && [ ! -L "$f" ] || continue
        git -c core.quotePath=false diff -U0 --src-prefix=a/ --dst-prefix=b/ --no-index -- /dev/null "$f" \
            2>/dev/null
        [ $? -le 1 ] || { echo "gate: the untracked file $f could not be read" >&2; exit 2; }
    done
}
ran=1
long=$( added \
    | LC_ALL=C awk '/^diff --git /{h=1} /^@@/{h=0; next}
           h && /^\+\+\+ b\//{f=substr($0,7); sub(/\t$/, "", f)}
           !h && /^\+/ && f ~ /\.(md|py|sh)$/ && f !~ /chadkit\/(log|tasks)\.md/ && f !~ /chadkit\/work\/[^\/]+\// \
           && f !~ /tests\/fixtures\/.*\.out\.md$/ \
           && f !~ /^chadkit\/workflows\/user-ck\// && f !~ /^\.claude\/agents\// \
           && (t=$0) && gsub(/[\200-\277]/, "", t) >= 0 && length(t) > 121 \
           && $0 !~ /https?:\/\// && $0 !~ /^\+\|/ \
           {print f": "length(t)-1" chars: "substr($0,2,60)"..."}' \
    | LC_ALL=C sort -u) || { echo "== long lines: the check could not run (the gate fails)"; status=1; long=; ran=0; }
if [ "$ran" = 0 ]; then :; elif [ -n "$long" ]; then
    echo "== long lines: added lines past 120 characters (wrap them)"
    printf '%s\n' "$long"
    status=1
else
    echo "== long lines: none added"
fi

# Em dashes: none in an added line of the same files, the local copy of shared workflows excepted. A pattern that
# must match one writes it as the escape, backslash u2014. The same failure guard.
ran=1
emdash=$( added \
    | LC_ALL=C awk '/^diff --git /{h=1} /^@@/{h=0; next}
           h && /^\+\+\+ b\//{f=substr($0,7); sub(/\t$/, "", f)}
           !h && /^\+/ && f ~ /\.(md|py|sh)$/ && index($0, "\342\200\224") \
           && f !~ /^chadkit\/workflows\/user-ck\// && f !~ /^\.claude\/agents\// \
           {print f": "substr($0,2,70)"..."}' \
    | LC_ALL=C sort -u) || { echo "== em dashes: the check could not run (the gate fails)"; status=1; emdash=; ran=0; }
if [ "$ran" = 0 ]; then :; elif [ -n "$emdash" ]; then
    echo "== em dashes: added lines carry one (write a normal dash, or \\u2014 in a pattern)"
    printf '%s\n' "$emdash"
    status=1
else
    echo "== em dashes: none added"
fi

# Linked references: an added line of a .md file that names a file or folder of the repository links to it. A
# reference is a run of path characters that, taken from the repository root or from the file's own folder, names
# a tracked path (the index included) or an untracked one git does not ignore, inside backticks or not; the text
# and target of a markdown link, the text
# of a full or collapsed reference link and a reference-link definition are not references. The log, the task lines,
# lines inside a fenced block, a work folder's evidence files and the local copy of shared workflows are exempt, and
# so is a file's own name inside it, which a synced file's footer holds. A
# reference keeps its leading dots, so
# a relative one is resolved from the file's folder; a check that cannot run fails the script (PLR-20261028-01,
# the python as user-ck fixed it, the guard around it this script's own since PT-038).
ran=1
unlinked=$( added | python3 -c '
import posixpath, re, subprocess, sys
tracked = set(subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True).stdout.split("\n")) - {""}
folders = {p[: i + 1] for p in tracked for i, ch in enumerate(p) if ch == "/"}
exempt = re.compile(r"^chadkit/(log|tasks)\.md$|^chadkit/work/[^/]+/|^chadkit/workflows/user-ck/|^\.claude/agents/")
link = re.compile(r"!?\[[^\]]*\]\([^)]*\)|\[[^\]]*\]\[[^\]]*\]|<https?://[^>]*>")
definition = re.compile(r"^[ \t]*\[[^\]]+\]:[ \t]*\S+")
token = re.compile(r"[A-Za-z0-9_./-]+")
fence = re.compile(r"^[ \t]*(`{3,}|~{3,})")
path, lineno, fenced = None, 0, []
sys.stdin.reconfigure(errors="replace")
for raw in sys.stdin:
    line = raw.rstrip("\n")
    if line.startswith("+++ b/"):
        path = line[6:].rstrip("\t")
        if not path.endswith(".md") or exempt.search(path):
            path = None
            continue
        fenced, opener = [], None
        for text in open(path, encoding="utf-8", errors="replace"):
            fenced.append(opener is not None)
            m = fence.match(text)
            if m and opener is None:
                opener = m.group(1)
            elif m and m.group(1)[0] == opener[0] and len(m.group(1)) >= len(opener):
                opener = None
        continue
    m = re.match(r"^@@ -\S+ \+(\d+)", line)
    if m:
        lineno = int(m.group(1))
        continue
    if path is None or not line.startswith("+"):
        continue
    n, lineno = lineno, lineno + 1
    if n <= len(fenced) and fenced[n - 1]:
        continue
    folder = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
    for t in token.findall(link.sub(" ", definition.sub(" ", line[1:]))):
        t = t.rstrip(".,:;")
        if not re.search(r"[A-Za-z]", t):
            continue
        here = posixpath.normpath(folder + t) + ("/" if t.endswith("/") else "")
        if {c for c in (t, here) if c in tracked} == {path}:  # itself only, as in the footer of a synced file (PT-058)
            continue
        if t in tracked or t in folders or here in tracked or here in folders:
            print(f"{path}:{n}: {t} is not a link")
' | sort -u) || { echo "== linked references: the check could not run (the gate fails)"; status=1; unlinked=; ran=0; }
if [ "$ran" = 0 ]; then :; elif [ -n "$unlinked" ]; then
    echo "== linked references: added lines name a file or folder without linking to it"
    printf '%s\n' "$unlinked"
    status=1
else
    echo "== linked references: every added reference is a link"
fi

# Evidence citations: every fixture docs/features.md or docs/similar.md cites, on any line, exists under
# tests/fixtures/, and each tested row of the features converter table cites a fixture pair (an .in.* and an .out.md,
# PT-015; similar.md since PT-042, where this project's column cites fixtures beside features.md rows; a "fixture NN"
# anywhere in either file, another tool's notes included, is read as this repository's). A citation is "fixture NN",
# "fixtures NN, NN" or "fixtures NN and NN"; a backticked `.suffix.md` or `.suffix.html` names the file NN-*.suffix
# of the fixture cited last before it in the same table cell, or line outside a table. The whole file is judged,
# not only added lines, since a fixture can be renamed or removed under a citation that did not change. A failure
# of the check itself fails the gate.
ran=1
cited=$( python3 -c '
import glob, re
converter = "## Markdown through Google\u0027s converter"
number = re.compile(r"\b[Ff]ixtures?\s+(\d{2}(?:(?:,\s*|,?\s+and\s+)\d{2})*)\b")
suffix = re.compile(r"`(\.[A-Za-z0-9.-]*\.(?:md|html))`")
cell = re.compile(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)")   # a pipe outside a code span
def pair(nn):
    return glob.glob(f"tests/fixtures/{nn}-*.in.*") and glob.glob(f"tests/fixtures/{nn}-*.out.md")
for path in ("docs/features.md", "docs/similar.md"):
  section = None
  for n, line in enumerate(open(path, encoding="utf-8"), 1):
    if line.startswith("## "):
        section = line.rstrip("\n")
    numbers = []
    for part in (cell.split(line) if line.startswith("|") else [line]):
        cites = [(m.end(), re.split(r",\s*|\s+and\s+", m.group(1))) for m in number.finditer(part)]
        numbers += [nn for _, nns in cites for nn in nns]
        for m in suffix.finditer(part):
            before = [nns[-1] for end, nns in cites if end <= m.start()]
            if before and not glob.glob(f"tests/fixtures/{before[-1]}-*{m.group(1)}"):
                print(f"{path}:{n}: no fixture {before[-1]} file ends in {m.group(1)}")
    for nn in sorted(set(numbers)):
        if not glob.glob(f"tests/fixtures/{nn}-*"):
            print(f"{path}:{n}: fixture {nn} has no file under tests/fixtures/")
    if path != "docs/features.md" or section != converter or not line.startswith("|"):
        continue
    cells = [c.strip() for c in cell.split(line.strip().strip("|"))]
    if len(cells) < 3 or cells[0] == "Feature" or cells[0].startswith("---"):
        continue
    if cells[1].strip("`").startswith("tested") and not any(pair(nn) for nn in numbers):
        print(f"{path}:{n}: tested row cites no fixture pair: {cells[0]}")
' | sort -u ) || { echo "== evidence citations: the check could not run (the gate fails)"; status=1; cited=; ran=0; }
if [ "$ran" = 0 ]; then :; elif [ -n "$cited" ]; then
    echo "== evidence citations: a doc cites a fixture that does not exist, or a tested features row cites no pair"
    printf '%s\n' "$cited"
    status=1
else
    echo "== evidence citations: every cited fixture exists; every tested converter row cites a pair"
fi

# Model version: AGENTS.md names the ChadKit model at the version chadkit/config.yaml names (PT-043), so a
# `chadkit upgrade` that leaves AGENTS.md behind is caught here. The same failure guard.
cfgv=$(sed -n 's/^chadkit-version:[[:space:]]*\([0-9.]*\).*/\1/p' chadkit/config.yaml)
agv=$(grep -o 'chadkit\.com/ver/[0-9.]*/CHADKIT-MODEL\.md' AGENTS.md | sed 's#.*/ver/\([0-9.]*\)/.*#\1#' | sort -u)
if [ -z "$cfgv" ] || [ -z "$agv" ]; then
    echo "== model version: the check could not run (the gate fails)"; status=1
elif [ "$cfgv" != "$agv" ]; then
    echo "== model version: AGENTS.md names $agv where chadkit/config.yaml names $cfgv (edit AGENTS.md)"; status=1
else
    echo "== model version: AGENTS.md and chadkit/config.yaml both name $cfgv"
fi

if [ "$status" -ne 0 ]; then
    echo "== gate checks FAILED"
    exit 1
fi
if [ "$cli" = 0 ] || [ "$skipped" = 1 ]; then
    echo "== gate checks passed, with checks skipped above (checks skipped above did not judge this change)"
else
    echo "== gate checks passed"
fi
