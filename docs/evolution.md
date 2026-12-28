# Bounded recursive improvement

Suppose several proposals explain an observation but leave the new computation unspecified. Forge can generate a local skill that asks its author to derive a missing intermediate quantity. If that intervention loses on new questions, a second contest tests a change in **how Forge chooses interventions**. Both selectors start with the same researcher. Their offspring answer the same new questions. A selector win changes future proposals. Its offspring must still beat the incumbent researcher on another batch.

## Run the software rehearsal

After [building the marketplace](../README.md#build-and-install), run from the checkout.

```bash
python3 -m evals.evolution
```

The rehearsal creates and removes a temporary project. Six scripted decisions across twelve fixture tasks exercise two updates of the selector, one researcher change and three rollbacks. The votes are invented. This checks state transitions and provides no estimate of research quality.

## What can change

| Layer | What Forge changes | What a win retains |
| --- | --- | --- |
| Researcher | A local `SKILL.md` and ordered proposal skills, composed from Wiki evidence or a [reviewed AutoSkills draft](autoskills.md) | The proposal guidance and skill order for this project |
| Generator | The mapping from a diagnosed difficulty to a design intervention | Only the generator policy, tested through two offspring |
| Feedback on the generator | How the next generator candidate uses results of earlier generator contests | A preference for scored interventions or for trying unused ones, subject to the same independent test |

The [mutation library](../forge_mutation.py) can construct an intermediate quantity, recode the state, transfer a relation from another field, derive an operation from a separating prediction or trace delayed learning. A new draft can reuse a recognized parent's design move. It keeps the base proposal skills and leads with the selected skills. A prior observation motivates a design hypothesis. It cannot establish that this hypothesis is correct.

The [selector](../forge_policy.py) stores separate credits for each diagnosis. Start with the diagnosis order. Skip the immediately preceding operation. A win moves an operation up two ranking positions, a decisive loss down two. A tie has zero credit. A selector contest compares two offspring, so a decisive result also updates the opposing operation. A failed selector change proposes switching between ranking by credit and preferring interventions with no trials. A researcher tie can also motivate trying an untested operation. These changes remain candidates until tested. Reusing an unchanged policy that produces an identical offspring consumes no batch.

The operator library, credit update code, grader, permissions, original plan and installed plugins stay fixed. The recursion is limited to the recorded policy and skill composition. Forge cannot rewrite the Python evaluator, train itself or install an upstream plugin through this interface.

## Set up one cohort

1. Use a project with a `proposal` step. Record a [scoped lesson](evidence.md) with its real supporting file. Select its ID from `evidence list`. Keep experimental and operational failures separate. Changed, synthetic, conflicted and audit-limited lessons cannot drive a mutation. An inadequate learning window can motivate a better design without ruling out long-run effects.
2. Have an evaluator keep a separate directory of previously unused questions outside the project. Use a fresh author context for each arm and task. Exclude development questions, examples used to design the skills, near duplicates and related versions of the same task. Keep answers and the test directory out of the authors' environments.
3. Use one directory per batch and one UTF-8 Markdown file per task. Use neutral ASCII names with letters, digits, hyphens or underscores. Batches are consumed in lexical order. Two distinct tasks per batch are the software minimum. Use more independent problems and multiple domains for any meaningful claim.

```text
holdouts/
  01/
    a.md
    b.md
  02/
    c.md
    d.md
  03/
    e.md
    f.md
```

```bash
p=../architecture-study
vault=../holdouts
python3 forge.py evidence list "$p"
python3 forge.py evolve init "$p" --holdouts "$vault" --model "fixed model and effort" --max-words 180
```

Replace the model label with the actual conditions. The default is **rehearsal**. It updates an isolated lineage. To use successful changes in the project's proposal step, add `--prospective` **at initialization**. A rehearsal cannot be converted to a prospective cohort. Keep one cohort per project. Use the same checkout for its lifetime.

Initialization reads the tasks to record their hashes. The project stores the manifest without the question texts. The protocol checks duplicate questions modulo headings, whitespace and Unicode normalization. It checks selected development files for directly repeated tasks. These checks cannot detect paraphrases, data previously seen by a model, or access outside the workflow.

## Propose and compare

Set `lesson` to the selected local ID. Repeat `--lesson` to supply more than one observation. Each new name reserves the next batch, even if the trial is abandoned.

```bash
python3 forge.py evolve propose "$p" r1 --lesson "$lesson" --auto
python3 forge.py evolve open "$p" r1 --holdouts "$vault"
```

- `--auto` proposes a researcher first. After a resolved non-win or a recorded regression for the same diagnosis, it proposes a generator comparison. A retained generator can then choose the next researcher. Unresolved votes and stale independent trials earn no credit.
- Without a switch, test a researcher directly. `--meta` specifically requests a generator comparison. It needs relevant prior outcomes and different offspring. `--autoskills NAME` uses a separately staged local draft. Those trials are outside the credit model for built-in operators.
- Inspect the proposal in `evolution/versions/r1/candidate/SKILL.md`. The trial journal records the source, policy, parent versions and expected change. Do not edit an arm after reservation.

For each task in `evolution/trials/r1/`, there are two version directories. Deliver **only** that author's `brief.md` in a fresh context. Capture the actual dispatched text as `sent.md` in the same directory and save the unsigned response as `answer.md`. Use the same model, effort and response limit. The authors work offline with supplied instructions. Do not let either author inspect the other arm or submit scores. The briefs test guidance and skill order. No native framework is launched.

```bash
python3 forge.py evolve blind "$p" r1
```

Give a separate reviewer only `review.md` and the blank `assessment.json` for one task. Keep `key.json` and author files private. Save the completed form as `assessment.json`. Assess importance, originality, distinguishing prediction and feasibility. Quote each answer exactly on each axis. Report equivalent or unresolved mechanisms explicitly. Use `none` if evidence is insufficient. Keep reasons independent of prose quality.

```bash
python3 forge.py evolve decide "$p" r1
python3 forge.py evolve status "$p"
python3 forge.py step "$p" proposal --json
```

The challenger must win the combined originality and prediction vote on a strict majority of tasks. A split vote on these two criteria counts as zero. No axis may have more losses than wins across the batch. Unknown mechanism identity or any `none` blocks retention and credit. This provisional decision rule carries no statistical significance guarantee. Use a new name and new questions for the next round.

The CLI checks dispatched bytes, answer lengths in whitespace-delimited words, packet hashes, labels, quotes, ballots and prior evidence. It cannot verify author identity, tool use, actual token spend, independence, honesty of judgments or novelty. Use a separate evaluator and retain independent copies of the manifest and judgments. The local journal detects accidental changes, but a user with full write access could recreate it.

## Apply, follow up and restore

In a prospective project, `step PROJECT proposal` and `doctor` use the retained researcher. New nonhistorical Idea Spark rounds put its guidance in each author's own `strategy.md`. The shared evidence and reviewer packet omit it. Existing rounds retain their original files. After a change or rollback, prepare a new round before continuing native work with a withdrawn strategy.

Use the following commands only for their respective cases.

```bash
python3 forge.py evolve followup "$p" r1 --lesson "$new_lesson" --outcome regression \
  --reason "The proposed distinction failed on a separate measured task"
python3 forge.py evolve rollback "$p" --reason "Withdraw the most recent retained change"
python3 forge.py evolve abandon "$p" r2 --reason "The two authors saw different inputs"
```

Register downstream evidence after the decision, with a new source. `support`, `regression` and `unclear` are researcher reports. An unresolved learning window requires `unclear`. Support never upgrades a vote to a scientific result. A regression withdraws the affected active change and its descendants and can inform a future selector proposal. A changed follow-up needs rechecking and cannot silently restore a withdrawn version.

Rollback restores the previous researcher and selector pair. Decide or abandon an open trial first. Earlier versions, outcomes and spent batches stay in the journal. `evolve status` shows the active stack, remaining batches, pending trial, follow-ups and recheck warnings. If an active dependency changes, resolve the discrepancy or roll back the affected change. A stale discarded trial cannot block unrelated fresh trials.

For the upstream ideas behind the design, see [workflow design credits](../NOTICE.md#workflow-design-credits).
