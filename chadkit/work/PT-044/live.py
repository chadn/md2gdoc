# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-044 live run: a file group of two files against Google, on a scratch Doc the run creates. Each step prints
what the command printed and what the files and the Doc's export then hold. `live.py <repo-root>`; the Doc edits
are Docs API requests, which stand in for a person typing and are not the same thing: inserted text takes the
style of the paragraph it lands in."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc as m  # noqa: E402

d = m.connect(None)
tmp = Path(tempfile.mkdtemp(prefix="pt044-"))
lead, notes = tmp / "tasks.md", tmp / "notes.md"
lead.write_text("# Scratch tasks (PT-044 live run)\n\n- [ ] T-001 First task\n- [ ] T-002 Second task\n\n"
                "Lead file's last paragraph.\n", encoding="utf-8")
notes.write_text("# Scratch notes\n\n- [ ] N-001 Write the plan\n- [ ] N-002 Review it\n\nNotes file's last "
                 "paragraph with a_snake_case word.\n", encoding="utf-8")


def run(*argv) -> int:
    code = m.main(list(argv), drive=lambda account, scope: d)
    print(f"   exit {code}")
    return code


def state() -> dict:
    return m.json.loads(m.state_path(lead).read_text(encoding="utf-8"))


def para(doc_id: str, text: str) -> dict:
    return next(el for el in d.get_doc(doc_id)["body"]["content"] if "paragraph" in el and text in "".join(
        e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"]))


def mark_lines(doc_id: str) -> list[str]:
    return [line for line in d.export(doc_id).split("\n") if "md2gdoc file" in line]


print("# 1. init with two files")
run("init", str(lead), str(notes), "--name", "md2gdoc PT-044 scratch (safe to delete)")
doc_id = state()["doc_id"]
print("   files in the state file:", state()["files"])
print("   the mark as the raw export has it:", mark_lines(doc_id))
print("   marks in the snapshot:", m.marks(state()["snapshot"]))
print("   footers: lead", m.split_footer(lead.read_text())[1][1], "notes", m.split_footer(notes.read_text())[1][1],
      "Doc", m.split_footer(m.normalize(d.export(doc_id)))[1][1])
run("sync", str(lead))

print("# 2. Doc-side: words added to N-002, a paragraph typed above the mark; then sync")
el = para(doc_id, "N-002")
d.batch_update(doc_id, [{"insertText": {"location": {"index": el["endIndex"] - 1}, "text": " twice"}}])
el = para(doc_id, "Lead file's last paragraph")
d.batch_update(doc_id, [{"insertText": {"location": {"index": el["endIndex"] - 1},
                                        "text": "\n\nTyped above the mark."}}])
run("sync", str(lead))
print("   notes.md has 'Review it twice':", "Review it twice" in notes.read_text())
print("   tasks.md has 'Typed above the mark.':", "Typed above the mark." in lead.read_text(),
      "; notes.md has it:", "Typed above the mark." in notes.read_text())

print("# 3. file-side: a word changed in notes.md only; then sync (the edit path)")
stamp = lead.stat().st_mtime_ns
notes.write_text(notes.read_text().replace("Write the plan", "Draft the plan"), encoding="utf-8")
run("sync", str(lead))
print("   the Doc's export has 'Draft the plan':", "Draft the plan" in d.export(doc_id))
print("   the mark in the raw export:", mark_lines(doc_id))
print("   tasks.md untouched by this sync:", lead.stat().st_mtime_ns == stamp)

print("# 4. file-side: a box ticked in tasks.md; then sync (the whole replace), then sync again")
lead.write_text(lead.read_text().replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
run("sync", str(lead))
print("   the mark in the raw export after the replace:", mark_lines(doc_id))
run("sync", str(lead))

print("# 5. Doc-side: the mark's text deleted; sync and pull refuse; put back by typing it; sync twice")
el = para(doc_id, "md2gdoc file: ")
d.batch_update(doc_id, [{"deleteContentRange": {"range": {"startIndex": el["startIndex"],
                                                           "endIndex": el["endIndex"] - 1}}}])
run("sync", str(lead))
run("pull", str(lead))
print("   notes.md still starts with its heading:", notes.read_text().startswith("# Scratch notes"))
d.batch_update(doc_id, [{"insertText": {"location": {"index": el["startIndex"]}, "text": "md2gdoc file: notes.md"}}])
print("   the mark typed back, as the raw export has it:", mark_lines(doc_id))
run("sync", str(lead))
run("sync", str(lead))
print("   the mark in the raw export at the end:", mark_lines(doc_id))
print("# files at the end")
for path in (lead, notes):
    print(f"--- {path.name}\n{path.read_text()}", end="")
print("# the scratch folder:", tmp)
