# What changes when a new observation arrives?

An early optimizer gain vanishes after matching update norms. A good response might propose a different update direction, improve the control, or keep the original prediction because the measurement came too soon. This example illustrates what a judge should look for. Use fresh problems and real records in a study.

[The offline helper](../evals/discovery.py) prepares six isolated briefs and five paired comparisons for each problem. It calls no models, starts no training and produces no scientific scores by itself. Use it on a new project with an active proposal step. The design compares the same Forge response against each alternative. Each contrast has **one observation per question**, even when the author used many seeds or premises.

| Arm | Author workflow |
| --- | --- |
| `plain` | Coding assistant without research plugins |
| `orchestra` | Orchestra creative thinking and ideation |
| `evo` | EvoScientist with research ideation |
| `studio` | Native ResearchStudio Idea Spark |
| `aris` | ARIS discovery and refinement |
| `forge` | Forge discovery, independent premises and synthesis |

Agentic Scientist v3 can evaluate a later implementation. Its search budget would make a poor control for a question about initial design alone.

## 1. Fix the problem and shared conditions

Use one project per problem. Put the same initial material in `reading.md` and a JSON file named `conditions.json` inside it. These illustrative settings declare an offline fixture. Choose real settings, a contemporary cutoff, and `prospective` or `replay` for real work. Record the **total** allowance per arm, including all retrieval, refinement, synthesis and the revision. Keep the same model, reasoning effort and permitted tools. Record deviations or unavailable runtimes.

```json
{
  "kind": "fixture",
  "as_of": "2025-01-01",
  "model": "test",
  "effort": "test",
  "tools": "local packet only",
  "budget": "one equal allowance per workflow including revision",
  "reviewer": "independent test reviewer"
}
```

```bash
p=../question-01
python3 forge.py init "$p" --question "Design an optimizer that retains its advantage after warmup" --through proposal
# Place conditions.json and reading.md in the project.
python3 -m evals.discovery prepare "$p" first --conditions conditions.json --source reading.md
```

Give each author only `comparisons/first/ARM/brief.md` in a fresh context with its authorized workflow. Save each unsigned response beside it as `initial.md`. Keep the later observation outside the authors' workspaces. Do not share the whole project. Review the provenance, date and content of each reading. Hash checks cannot detect a model's prior knowledge of a published answer.

## 2. Freeze the first answers and disclose one observation

After the first pass, place `observation.md` in the project. Keep logs and identifiers out of shared materials. The update records which first answers were present and fingerprints them. Missing arms stay missing.

```bash
python3 -m evals.discovery update "$p" first --observation observation.md
```

Give each returning author their own `comparisons/first/update/ARM/brief.md`. The packet contains that author's first answer and the common observation. Collect `revision.md` beside it. Record the actual shared conditions and costs independently. Put the six run records in project file `runs.json`. The example illustrates one submission and five missing runs. A submitted arm needs a distinct project-relative trace. Include a nonempty `deviation` if its conditions differed.

```json
{
  "plain": {"status":"submitted", "usage":"fixture", "coverage":"packet only", "trace":"logs/plain.txt"},
  "orchestra": {"status":"missing", "reason":"example"},
  "evo": {"status":"missing", "reason":"example"},
  "studio": {"status":"missing", "reason":"example"},
  "aris": {"status":"missing", "reason":"example"},
  "forge": {"status":"missing", "reason":"example"}
}
```

## 3. Compare five pairs

```bash
python3 -m evals.discovery pairs "$p" first --runs runs.json
```

This builds local Arena rounds such as `arena/first-plain` and `arena/first-studio`. For each complete pair, copy only `review.md` and `assessment.json` into a neutral workspace with a fresh reviewer. Inspect unsigned answers for identifying clues. Hide the round name, key and all other comparisons. The reviewer scores importance, originality, distinguishing prediction, feasibility and **revision**. A justified decision to retain the initial prediction can win. Use exact quotes and preserve ties, unresolved mechanisms and no-winner judgments.

```bash
# After collecting each assessment, reveal that pair once.
python3 forge.py arena reveal "$p" first-plain --assessment assessment.json
# Include incomplete and unreviewed pairs in the report.
python3 forge.py arena report "$p"/arena/first-*
```

Use [Arena's interpretation rules](discovery.md#paired-review-across-problems). Keep the five contrasts separate. The same Forge answer appears in all five. Analyze uncertainty across independent questions, retain missing runs and report costs. A new study name preserves previous artifacts. To measure research yield, follow surviving operations through independent novelty review, matched training over the predicted learning window and a separate final evaluation. Count retained mechanisms per unit cost after deduplicating equivalent operations. A preference vote cannot establish that outcome.
