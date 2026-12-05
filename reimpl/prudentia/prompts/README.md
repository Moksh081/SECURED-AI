# PRUDENTIA planner prompts (not included)

The three planner prompts are copied word for word from Kolluri et al., "Optimizing Agent Planning for Security and Autonomy" (arXiv:2602.11416v1), Appendix D, so they are not redistributed here.

To run PRUDENTIA, create these files with the text from the paper:

| File | Source |
|---|---|
| `basic_planner.txt` | App. D.1 (PDF p. 22) |
| `fides_planner.txt` | App. D.2 (PDF pp. 22–25) |
| `prudentia_planner.txt` | App. D.3 (PDF pp. 25–30) |

Each file starts with a `<!-- PROVENANCE ... -->` header comment, which `reimpl/prompt_io.read_prompt` removes before the prompt is used.
