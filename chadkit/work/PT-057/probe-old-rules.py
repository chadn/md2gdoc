"""PT-057: does today's normalizer, run over what an older one left, give what it gives for the raw export?

For every commit that changed md2gdoc.py, its `normalize` is run on each fixture export (`*.out.md`, with the
fixture's source where it has one), as that day's state file would hold it; today's `normalize` is run on that, as
`load_state` does for a line the file no longer holds, and compared with today's `normalize` of the raw export. Equal means a state file of that
day reads the Doc as unchanged once refreshed. Run from the repository root: python3 chadkit/work/PT-057/probe-old-rules.py
"""
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def cases():
    for path in sorted(FIXTURES.glob("*.out.md")):
        src = path.with_name(path.name.split(".")[0] + ".src.md")
        yield path.name, path.read_text(encoding="utf-8"), src.read_text(encoding="utf-8") if src.exists() else None


def call(fn, text, src):
    try:
        return fn(text, src)
    except TypeError:
        return fn(text)


commits = [line.split(" ", 2) for line in git("log", "--reverse", "--format=%h %as %s", "--", "md2gdoc.py").splitlines()]
seen: dict[tuple, str] = {}
print(f"{len(commits)} commits changed md2gdoc.py; a line per commit whose normalizer gave other texts than the one before")
with tempfile.TemporaryDirectory() as tmp:
    for sha, day, subject in commits:
        source = Path(tmp) / f"old_{sha}.py"
        source.write_text(git("show", f"{sha}:md2gdoc.py"), encoding="utf-8")
        spec = importlib.util.spec_from_file_location(f"old_{sha}", source)
        old = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = old  # dataclasses look the module up by name
        try:
            spec.loader.exec_module(old)
            stored = {name: call(old.normalize, text, src) for name, text, src in cases()}
        except Exception as e:
            print(f"{sha} {day} not run: {type(e).__name__}: {e}")
            continue
        key = tuple(stored.values())
        if key in seen:
            continue
        seen[key] = sha
        stale, healed, left = [], [], []
        for name, text, src in cases():
            today = md2gdoc.normalize(text, src)
            if stored[name] == today:
                continue
            stale.append(name)
            (healed if md2gdoc.normalize(stored[name], src) == today else left).append(name)
        print(f"{sha} {day} stale on {len(stale)} fixtures, refreshed to today's on {len(healed)}, "
              f"still other on {len(left)}{': ' + ', '.join(left) if left else ''}  | {subject[:50]}")
