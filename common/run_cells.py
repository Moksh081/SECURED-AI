"""Execute only selected cells (by adb_cell id) of notebooks in their own kernels and save
the outputs into the notebook.

    envs/jupyter/.venv/Scripts/python -m common.run_cells 4 5 6 -- notebooks/L1*/01_*.ipynb ...

Approved paid runs (user must have approved them in the conversation):

    ... -m common.run_cells 4 5 setup 7 --approve 7 [--timeout 3000] -- notebooks/<...>.ipynb

`--approve 7` sets `RUN_APPROVED = True` ONLY in memory for cell 7 while it executes; the notebook is saved with the
cell's original source (RUN_APPROVED = False) and its outputs.
"""
from __future__ import annotations

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
GUARD = "RUN_APPROVED = False"


def run(nb_path: Path, cell_ids: list[str], approve: list[str] | None = None, timeout=600) -> list[str]:
    approve = approve or []
    nb = nbformat.read(nb_path, as_version=4)
    kernel = nb.metadata["kernelspec"]["name"]
    client = NotebookClient(nb, kernel_name=kernel, timeout=timeout, allow_errors=True,
                            resources={"metadata": {"path": str(nb_path.parent)}})
    statuses = []
    with client.setup_kernel():
        for idx, cell in enumerate(nb.cells):
            cid = str(cell.metadata.get("adb_cell", ""))
            if cell.cell_type != "code" or cid not in cell_ids:
                continue
            original = cell.source
            if cid in approve:
                if GUARD not in original:
                    statuses.append(f"cell {cid}: SKIPPED (no '{GUARD}' guard found)")
                    continue
                cell.source = original.replace(GUARD, "RUN_APPROVED = True", 1)
            try:
                client.execute_cell(cell, idx)
            finally:
                cell.source = original  # the saved notebook always keeps the guard at False
            err = [o for o in cell.get("outputs", []) if o.get("output_type") == "error"]
            statuses.append(f"cell {cid}: {'ERROR ' + err[0]['ename'] if err else 'ok'}")
    nbformat.write(nb, nb_path)
    return statuses


if __name__ == "__main__":
    args = sys.argv[1:]
    sep = args.index("--")
    ids, paths = args[:sep], args[sep + 1:]
    approve, timeout = [], 600
    if "--timeout" in ids:
        i = ids.index("--timeout")
        timeout = int(ids[i + 1])
        ids = ids[:i] + ids[i + 2:]
    if "--approve" in ids:
        i = ids.index("--approve")
        approve, ids = ids[i + 1:], ids[:i]
    for p in paths:
        pp = Path(p) if Path(p).is_absolute() else ROOT / p
        try:
            print(pp.relative_to(ROOT), "|", "; ".join(run(pp, ids, approve, timeout)))
        except Exception as e:
            print(pp.relative_to(ROOT), "| FAILED:", type(e).__name__, str(e)[:200])
