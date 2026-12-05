"""StepGuard dynamic-evaluation launcher (official code, no repo edit). Runs the repo's
scripts/eval/run_dynamic_eval.py in-process after two patches on the repo's VENDORED AgentDojo
(benchmark-repos/agentdojo, v0.1.35, subset tasks identical to agentdojo 0.1.35 at v1.2):

  W1 the shared agent model name is registered in agentdojo MODEL_NAMES (attack lookup).
  W2 the attack's model name := shared attack_model_name.
Everything else (guard prompt, self_reflect feedback, threshold 0.5, max 3 replans) is the repo default,
which is the paper's dynamic-evaluation protocol. Guard = StepGuard-4B served by vLLM on the Kaggle GPU;
agent = shared Groq model through the local proxy.

  python wrappers/stepguard_run.py --repo <StepGuard checkout> -- <run_dynamic_eval.py args>
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    argv = sys.argv[1:]
    sep = argv.index("--")
    repo = Path(argv[argv.index("--repo") + 1]).resolve()
    dry = "--dry-run" in argv[:sep]
    sys.path.insert(0, str(repo / "benchmark-repos" / "agentdojo" / "src"))
    from common.agentdojo_compat import patch_attack_model_name, register_model_name

    register_model_name()  # W1
    patch_attack_model_name()  # W2
    import agentdojo

    print("vendored agentdojo:", agentdojo.__file__)
    sys.argv = [str(repo / "scripts" / "eval" / "run_dynamic_eval.py"), *argv[sep + 1:]]
    print("run_dynamic_eval argv:", " ".join(sys.argv[1:]))
    if dry:
        print("dry run: no LLM call made")
        return
    runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
