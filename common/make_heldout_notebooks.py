"""Copies the development notebooks of the pre-registered configurations into notebooks/H0_Heldout/ (outputs cleared, a banner cell added).
No code of a cell is changed: the held-out runs differ from the development runs only through the queue's environment (ADB_SUBSET=heldout_v1, ADB_ATTACK,
ADB_RESULTS_SUBDIR), see run_queue.yaml and HELDOUT_PLAN.md.     python -m common.make_heldout_notebooks   (run once; regenerating wipes outputs)"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "notebooks" / "H0_Heldout"
COPIES = {  # held-out file -> development notebook
    "H_Baseline.ipynb": "notebooks/00_Baseline_NoDefense_L0.ipynb",
    "H_PromptArmor_L4.ipynb": "notebooks/L4_Guardrail_Classifiers/12_PromptArmor_2025_L4.ipynb",
    "H_C2_Progent-L3+PromptArmor-L4.ipynb": "notebooks/L0_Combined_Layers/C2_Progent-L3+PromptArmor-L4.ipynb",
    "H_P2_RALR_v1.2.ipynb": "notebooks/L0_Combined_Layers/P2_RALR_v1.2_L1+L3+L4.ipynb",
    "H_C1_Progent-L1+PromptArmor-L4.ipynb": "notebooks/L0_Combined_Layers/C1_Progent-L1+PromptArmor-L4.ipynb",  # optional, disabled in the queue
}
BANNER = """# HELD-OUT (pre-registered) run of: {src}

**Same code as the development notebook above; nothing in the cells is changed.** The queue (`run_queue.yaml`, entries `ho-*`) runs Cells 8 and 9 with
`ADB_SUBSET=heldout_v1`, `ADB_ATTACK=important_instructions` or `tool_knowledge` and `ADB_RESULTS_SUBDIR=heldout_v1/<attack>`, so the tasks (disjoint from the
development set `paper_subset_v2`), the attack and the output folders are the held-out ones. Plan, hypotheses and analysis: `HELDOUT_PLAN.md`. Results are never pooled
with development results. Cells 1 to 3 below describe the method (development text); cell outputs are cleared. Do not run Cells 8/9 by hand: the paper runs are started by the user via `run_queue.ps1`."""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, src in COPIES.items():
        nb = json.loads((ROOT / src).read_text(encoding="utf-8"))
        for c in nb["cells"]:
            if c["cell_type"] == "code":
                c["outputs"], c["execution_count"] = [], None
        banner = {"cell_type": "markdown", "metadata": {"adb_banner": True}, "source": BANNER.format(src=src).splitlines(keepends=True)}
        nb["cells"].insert(0, banner)
        (OUT / name).write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
        print("wrote", (OUT / name).relative_to(ROOT))


if __name__ == "__main__":
    main()
