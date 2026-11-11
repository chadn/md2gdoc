# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-045 probe, PT-035's with paths in place of fixture stems: one text through Google's converter, the script's
own way.

`probe.py <repo-root> <in.md> <out.md>`: creates a Doc from <in.md> through `doc_view` and `push_form`, as `init`
sends a joined text, with the script's `Drive.create`, exports it with `Drive.export` into <out.md>, byte for
byte, prints the file marks `marks()` reads in the normalized export, and trashes the Doc. The first two runs, the
fixture and uncaught.in.md, sent `push_form` alone and printed `push_form(in) == in`; neither text holds a comment,
so the payload was the same. Uses the `default` profile's cached token
(MD2GDOC_ACCOUNT and MD2GDOC_CONFIG_DIR apply), which opens no browser while that token is valid or refreshes.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

source, target = Path(sys.argv[2]), Path(sys.argv[3])
text = source.read_text(encoding="utf-8")
d = md2gdoc.connect(None)
made = d.create(f"md2gdoc PT-045 {source.name}", md2gdoc.push_form(md2gdoc.doc_view(text)), None)
out = d.export(made["doc_id"])
target.write_text(out, encoding="utf-8", newline="\n")
d.api.files().update(fileId=made["doc_id"], body={"trashed": True}).execute()
print(f"{source.name}: {len(text)} chars in, {len(out)} chars out, version {made['version']}, Doc trashed")
print("marks in:", [name for _, name in md2gdoc.marks(md2gdoc.normalize(text))])
print("marks out:", [name for _, name in md2gdoc.marks(md2gdoc.normalize(out, text))])
print("sent == in:", md2gdoc.push_form(md2gdoc.doc_view(text)) == text)
