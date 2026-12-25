"""PT-082: what the next sync of chadkit/tasks.md does on the model of a gdoc, from the text last synced (the state
file's `local`) to the file as it stands or, with a commit as the one argument, as that commit has it, and the same with every `[?]` and `[/]` mark made
`[ ]`. Offline."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in ("tests/roundtrip", "tests", "."):
    sys.path.insert(0, str(ROOT / p))
import replay as R  # noqa: E402

FILE = ROOT / "chadkit/tasks.md"


def main() -> int:
    last = json.loads((FILE.parent / (FILE.name + ".gdoc.json")).read_text(encoding="utf-8"))["local"]
    rev = sys.argv[1] if len(sys.argv) > 1 else None
    now = R.git(str(ROOT), "show", f"{rev}:chadkit/tasks.md") if rev else FILE.read_text(encoding="utf-8")
    before, after = R.body(last, True), R.body(now, True)
    marks = len(re.findall(r"^- \[[?/]\]", now, re.M))
    print(f"marks [?] or [/] in the file: {marks}")
    print("as it stands:", *R.outcome(before, after)[:2])
    print("marks made [ ]:", *R.outcome(before, re.sub(r"^- \[[?/]\]", "- [ ]", after, flags=re.M))[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
