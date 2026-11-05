# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-037 probe 3, read only: plan the edits for a one-word change of the task list against the live Doc and report
the Fallback, if any, with the line that raised it."""
import json, sys, traceback
sys.path.insert(0, "/Users/chad/src/md2gdoc")
import md2gdoc  # noqa: E402
d = md2gdoc.connect(None)
doc_id = json.load(open("/Users/chad/src/md2gdoc/chadkit/tasks.md.gdoc.json"))["doc_id"]
old = md2gdoc.normalize(d.export(doc_id))
for n, l in enumerate(old.split("\n"), 1):
    try: md2gdoc.inline(md2gdoc.Line(l).body if l.strip() else "")
    except md2gdoc.Fallback as e: print("export line", n, e.args, repr(l[:90]))
new = old.replace("Evidence and shape in chadkit/work/PT-037.md.", "Evidence and shape in chadkit/work/PT-037.md, probe.", 1)
assert new != old
doc = d.get_doc(doc_id)
try:
    reqs = md2gdoc.plan_edits(doc, old, new); print("plan:", len(reqs), "requests")
except md2gdoc.Fallback as e:
    print("Fallback", e.args); traceback.print_exc(limit=4)
