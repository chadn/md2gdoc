# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-047 live run: the footer as a label and a `*` list, against Google, on scratch Docs the run creates and then
trashes. `live.py <repo-root>`. Each step prints what the command printed, the Doc's raw export around the change,
and the list ids of the Doc's bulleted paragraphs, so a fresh list shows as its own id."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc as m  # noqa: E402

d = m.connect(None)
tmp = Path(tempfile.mkdtemp(prefix="pt047-"))
made: list[str] = []


def run(*argv) -> int:
    code = m.main(list(argv), drive=lambda account, scope: d)
    print(f"   exit {code}")
    return code


def doc_id(md: Path) -> str:
    return m.json.loads(m.state_path(md).read_text(encoding="utf-8"))["doc_id"]


def tail(doc: str, n: int = 9) -> None:
    print("   raw export, last lines:", d.export(doc).rstrip("\n").split("\n")[-n:])


def lists(doc: str) -> None:
    out = []
    for el in d.get_doc(doc)["body"]["content"]:
        p = el.get("paragraph")
        if p and "bullet" in p:
            text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).strip()
            out.append((p["bullet"]["listId"][-6:], text[:28]))
    print("   bulleted paragraphs (list id, text):", out)


def footer_ok(md: Path) -> None:
    doc = doc_id(md)
    print("   file footer:", m.split_footer(md.read_text(encoding="utf-8"))[1] is not None,
          "; Doc footer:", m.split_footer(m.normalize(d.export(doc)))[1] is not None)


print("# A. init, a file ending in a paragraph; then sync; then a body change pushed")
a = tmp / "a.md"
a.write_text("# Scratch A (PT-047 live run)\n\nA paragraph that ends the body.\n", encoding="utf-8")
run("init", str(a), "--name", "md2gdoc PT-047 scratch A (safe to delete)")
made.append(doc_id(a))
tail(doc_id(a)); lists(doc_id(a)); footer_ok(a)
run("sync", str(a))
a.write_text(a.read_text().replace("A paragraph that", "A paragraph, changed, that"), encoding="utf-8")
run("push", str(a))
run("sync", str(a))

print("# B. init, a file ending in a checklist, as tasks.md; then sync")
b = tmp / "b.md"
b.write_text("# Scratch B (PT-047 live run)\n\n- [ ] T-001 First task\n- [ ] T-002 Second task\n", encoding="utf-8")
run("init", str(b), "--name", "md2gdoc PT-047 scratch B (safe to delete)")
made.append(doc_id(b))
tail(doc_id(b)); lists(doc_id(b)); footer_ok(b)
run("sync", str(b))
print("# B2. a task line appended after the footer, as `chadkit task add` does; then sync")
b.write_text(b.read_text() + "- [ ] T-003 Appended by a tool\n", encoding="utf-8")
run("sync", str(b))
tail(doc_id(b)); lists(doc_id(b)); footer_ok(b)
run("sync", str(b))

print("# C. a Doc with the footer of three paragraphs from before PT-047, attached; then a change pushed")
c = tmp / "c.md"
body = "# Scratch C (PT-047 live run)\n\n- [ ] T-001 First task\n"
made_c = d.create("md2gdoc PT-047 scratch C (safe to delete)", body + "\nmd2gdoc sync last change: 2026-11-01 "
                  "10:00am PST\n\n`c.md`\n\nhttps://example.com/old-footer\n", None)
made.append(made_c["doc_id"])
run("init", str(c), "--doc", made_c["doc_id"])
tail(made_c["doc_id"]); footer_ok(c)
print("   the file:", c.read_text().split("\n"))
c.write_text(c.read_text().replace("First task", "First task, changed"), encoding="utf-8")
run("push", str(c))
tail(made_c["doc_id"]); lists(made_c["doc_id"]); footer_ok(c)
run("sync", str(c))

print("# D. in A: a new first `*` item before a `*` list, and a new two-item `*` list after a paragraph")
a.write_text(a.read_text().replace("changed, that ends the body.\n", "changed, that ends the body.\n\n"
             "* Star one\n* Star two\n"), encoding="utf-8")
run("push", str(a))
a.write_text(a.read_text().replace("* Star one\n", "* Star zero\n* Star one\n"), encoding="utf-8")
run("push", str(a))
a.write_text(a.read_text().replace("* Star two\n", "* Star two\n\nAnother paragraph.\n\n* New one\n* New two\n"),
             encoding="utf-8")
run("push", str(a))
tail(doc_id(a), 14); lists(doc_id(a))
run("sync", str(a))

print("# files at the end")
for path in (a, b, c):
    print(f"--- {path.name}\n{path.read_text()}", end="")
for doc in made:
    d.api.files().update(fileId=doc, body={"trashed": True}, supportsAllDrives=True).execute()
print("# trashed", len(made), "scratch Docs; the scratch folder:", tmp)
