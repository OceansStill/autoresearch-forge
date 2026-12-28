# Does an archive help choose the next method?

On the [2021Q3 AMLB archive](https://github.com/PGijsbers/amlb-results/blob/43a87ff4c44f847f5c785ca1c8714c8e9ddfb7f0/data/amlb_2021Q3.csv), the first proposed change chose a method separately for each task type. In one test group, it changed four choices and all four did worse. In the other, it made exactly the same choices as the fixed rule. Forge kept the fixed rule.

This is a **retrospective test of method selection**. It shares the edit ranking and two-comparison acceptance logic with the [proposal workflow](evolution.md). Methods, candidate changes and utility here are specific to the archive. No model writes a proposal, no blind review takes place and no project is updated. A positive result here would still leave scientific creativity unmeasured.

## Reproduce the example

Run from a checkout with Python 3.9 or later. Use a new working directory for the results. Only the first download requires a network connection.

```bash
out=$(mktemp -d)
curl -fLsS https://raw.githubusercontent.com/PGijsbers/amlb-results/43a87ff4c44f847f5c785ca1c8714c8e9ddfb7f0/data/amlb_2021Q3.csv -o "$out/amlb.csv"
python3 -m evals.amlb "$out/amlb.csv" > "$out/archive.json"
python3 forge.py evolve replay "$out/archive.json" > "$out/report.json"
```

The [importer](../evals/amlb.py) requires SHA-256 `3d48f5b8ffa836c34fd9741d970ab64704f945bdbe957b053577a1bd9ff4725c`. It reads the one-hour allowance (`1h8c_gp3`). It excludes the constant predictor and classification-only `autosklearn2`. The 11 remaining alternatives cover 41 binary, 30 multiclass and 33 regression tasks. Each task has ten folds. We charge 267 empty results and one absent result a joint last place. This penalty and the grouping below are Forge choices. Consult [Gijsbers et al., JMLR 2024](https://www.jmlr.org/papers/v25/22-0493.html) for the original design and limitations.

## What happened

Each row compares the challenger to its incumbent. One family casts one vote. The mean difference is in fractions of competing methods beaten, on a scale from zero to one for each method.

| Change | Held-out group | Wins | Losses | Ties | Mean difference |
| --- | --- | ---: | ---: | ---: | ---: |
| Choose by task type | A | 0 | 4 | 6 | −0.099 |
| Choose by task type | B | 0 | 0 | 10 | 0 |
| Optimize the lower half of ranks | C | 0 | 0 | 10 | 0 |
| Optimize the lower half of ranks | D | 0 | 0 | 10 | 0 |
| Retained rule against the strongest fixed choice on development data | Final | 0 | 0 | 19 | 0 |

Both changes failed to qualify. After fitting on 80 development families, both sides selected `AutoGluon_benchmark`. The final tie follows from identical choices. It leaves the relative performance of different strategies unresolved. The replay cannot establish which framework works best today. The dataset was public and the analysis was retrospective. No statistical independence or preregistration is claimed.

## How the replay works

1. Use one score for each method on the same observation. Rank within the observation by the fraction of other methods beaten, giving half credit for ties. Average within a task and then within a family. This avoids pooling AUC, negative log loss and negative RMSE directly.
2. Keep five related pairs together across all folds. These pairs involve the airline tasks, KDDCup09, QSAR-TID, wine quality and the two software-defect tasks. This gives 99 families. Review the [mapping](../evals/amlb.py) for your own analysis. Other dependencies may remain.
3. Sort families by the hash of a fixed prefix and their ID. Deal them round-robin into five groups. Alternate fit and test families within each of the first four groups. Keep the fifth group separate. Every candidate and incumbent share the same fit data and predictions cost one method per task. Alphabetical order breaks exact ties.
4. Start with the method with the highest mean rank on fit families. First try fitting separately by known context, falling back to the pooled choice for unseen contexts. A change needs a strict majority of family wins **and** a positive mean difference in each of two disjoint comparisons.
5. Use the spent first two comparisons to choose the next edit of the surviving rule. Compare optimizing the mean of the lower half of ranks, rounded up, with maximizing frequency of first place. Each edit gets the sum of its paired mean changes divided by one plus the number of observations. The lower-half rule wins exact ties by fixed order. Repeat the two comparisons on fresh groups. In this archive the two edit estimates tied at zero.
6. Refit the retained recipe and the strongest fixed baseline on the first four groups combined. Measure once on the final group. The last challenger also appears in a diagnostic field. Neither final result affects selection. The report includes the file digest, partitions, learned choices and paired outcomes.

## Use another matched archive

`evolve replay` accepts a JSON array. One observation has this shape.

```json
{"family":"family-07","task":"task-19","context":"short-series","scores":{"method-a":0.57,"method-b":0.62,"method-c":null}}
```

Use finite higher-is-better values, one common set of alternative names, and `null` only for documented failures. Supply at least one measured result per row. Avoid comparing methods with different budgets. Context must be available before observing results. Assign closely related tasks to the same family and folds of one task the same task ID. Five blocks with two fit and two test families per development block require at least 20 families. This mechanical minimum provides no power guarantee. Forge cannot infer hidden leakage, verify the grouping or reconstruct missing counterfactuals. A collection of unrelated idea reports with no matched outcomes is unsuitable.
