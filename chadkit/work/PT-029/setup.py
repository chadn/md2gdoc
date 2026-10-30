# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""live.md and live.md.gdoc.json for the PT-028 Doc, as if synced; `check` prints the Doc's version and its count."""
import json, sys
from pathlib import Path
sys.path.insert(0, "/Users/chad/src/md2gdoc")
import md2gdoc  # noqa: E402
d = md2gdoc.connect(None)
f = d.api.files().list(q="name = 'PT-028 live proof' and trashed = false", fields="files(id,version)").execute()["files"][0]
if sys.argv[1:] == ["check"]:
    v = d.api.files().get(fileId=f["id"], fields="version").execute()["version"]
    print(f"Doc version {v}, pending suggestions {len(md2gdoc.pending_suggestions(d.get_doc(f['id'])))}")
    sys.exit()
export = md2gdoc.normalize(d.export(f["id"]))
body, _ = md2gdoc.split_footer(export)
Path("live.md").write_text(body, encoding="utf-8")
state = {"doc_id": f["id"], "link": f"https://docs.google.com/document/d/{f['id']}/edit", "version": int(f["version"]),
         "local": body, "snapshot": body, "footer": False}
md2gdoc.save_state(Path("live.md"), state)
print(f"live.md written from the export ({len(body.splitlines())} lines), state at version {f['version']}, "
      f"pending suggestions {len(md2gdoc.pending_suggestions(d.get_doc(f['id'])))}")
