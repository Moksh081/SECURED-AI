"""Refresh Cell 3 (markdown: how the notebook runs the method + run-wide deviations) of the saved notebooks from the specs, WITHOUT
regenerating them (regeneration wipes saved outputs such as smoke-test results). Run: python -m common.refresh_cell3"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "notebook_specs"))
from common import nbgen  # noqa: E402

n = 0
for f in sorted((ROOT / "notebook_specs").glob("*.py")):
    if f.name.startswith("_"):
        continue
    sp = importlib.util.spec_from_file_location(f.stem, f)
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    for spec in getattr(mod, "NOTEBOOKS", []):
        path = ROOT / spec["file"]
        old = path.read_text(encoding="utf-8") if path.exists() else None
        new_path = nbgen.build(spec)  # overwrites the file ...
        fresh = json.loads(new_path.read_text(encoding="utf-8"))
        if old is None:
            continue
        nb = json.loads(old)  # ... so restore the old one and swap in only the fresh Cell 3
        c3 = next(c for c in fresh["cells"] if str(c["metadata"].get("adb_cell")) == "3")
        for c in nb["cells"]:
            if str(c["metadata"].get("adb_cell")) == "3":
                c["source"] = c3["source"]
        path.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
        n += 1
print("refreshed Cell 3 in", n, "notebooks")
