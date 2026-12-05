"""One-off helper: add the 'arXiv version used' / 'Citation key(s)' rows to Cell 1 of the saved notebooks WITHOUT regenerating them
(regeneration wipes saved outputs). The specs (notebook_specs/_common.py, n00_baseline.py) produce the same rows for future regenerations.
Run: python -m common.patch_cell1
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from common.citations import cite_rows_md  # noqa: E402

for p in sorted((ROOT / "notebooks").rglob("*.ipynb")):
    if p.name.startswith("99_"):
        continue
    nb = json.loads(p.read_text(encoding="utf-8"))
    for c in nb["cells"]:
        if str(c.get("metadata", {}).get("adb_cell")) != "1" or c["cell_type"] != "markdown":
            continue
        src = "".join(c["source"]) if isinstance(c["source"], list) else c["source"]
        if "Citation key(s)" in src:
            print("already:", p.name)
            break
        m = re.search(r"^\| \*\*Paper\*\* \| (.*) \|$", src, re.M)
        code = re.search(r"^\| \*\*Official code\*\* \| (.*) \|$", src, re.M)
        if not m:
            print("NO Paper row:", p.name)
            break
        new = src.replace(m.group(0), m.group(0) + "\n" + cite_rows_md(m.group(1), code.group(1) if code else "").rstrip("\n"), 1)
        c["source"] = new
        p.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
        print("patched:", p.name)
        break
