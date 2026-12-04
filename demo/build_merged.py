#!/usr/bin/env python3
"""Build the merged Mya04 browser-only TUI: inject archive.json into the
merged template (~/workspace/mya04/demo/index.template.html, produced by
merge_tui.py) and write the single self-contained file to
  ~/workspace/mya04/demo/index.html
and stage it at
  ~/workspace/ceti-pages/mya04/index.html
Usage: python3 ~/workspace/mya04/demo/build_merged.py
Reproducible: merge_tui.py + this script, in that order. No deploy."""
import json, os, shutil

HOME = os.path.expanduser("~")
TPL = os.path.join(HOME, "workspace/mya04/demo/index.template.html")
ARCHIVE = os.path.join(HOME, "workspace/mya04/demo/archive.json")
OUT = os.path.join(HOME, "workspace/mya04/demo/index.html")
STAGE = os.path.join(HOME, "workspace/ceti-pages/mya04/index.html")

tpl = open(TPL, encoding="utf-8").read()
archive = open(ARCHIVE, encoding="utf-8").read()
assert "/*ARCHIVE_JSON*/" in tpl, "placeholder missing in merged template"
data = json.loads(archive)
assert len(data["patterns"]) == 1364, f"patterns {len(data['patterns'])} != 481"
assert len(data["facts"]) == 1956, f"facts {len(data['facts'])} != 1695"
assert "MYA04-MODEL-LOADER" not in tpl and "MYA04-VIEWS" not in tpl, "unmerged marker in template"
assert "mya04.darknet.ca" not in tpl, "Linode API host in template"
html = tpl.replace("/*ARCHIVE_JSON*/", archive)
assert "/*ARCHIVE_JSON*/" not in html
assert "MYA04-MODEL-LOADER" not in html and "mya04.darknet.ca" not in html
for path in (OUT, STAGE):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"wrote {path} ({os.path.getsize(path)} bytes)")
print(f"patterns: {len(data['patterns'])}, facts: {len(data['facts'])}")
print("SICHI mentions:", html.count("SICHI"))
