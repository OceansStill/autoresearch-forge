# Bounded recursive improvement

Suppose several proposals explain an observation but leave the new computation unspecified. Forge can generate a local skill that asks its author to derive a missing intermediate quantity. If that intervention loses on new questions, a second contest tests a change in **how Forge chooses interventions**. Both selectors extend the same current researcher, then each extends a second shared design. Each pair faces its own unused questions. Winning both comparisons changes how Forge proposes the next skill. Its offspring must still beat the incumbent researcher on another batch.

For a lesson from a completed run, [evaluate the diagnostic](field-learning.md) and [connect the observation to a proposal trial](lesson-bridge.md). The two comparisons have separate outcomes.

## Run the software rehearsal

After [building the marketplace](../README.md#build-and-install), run from the checkout.

```bash
python3 -m evals.evolution
```

The rehearsal creates and removes a temporary project. Six scripted decisions across 18 fixture tasks exercise two updates of the selector, one researcher change and three rollbacks. The votes are invented. This checks state transitions and provides no estimate of research quality.

## What can change

| Layer | What Forge changes | What a win retains |
| --- | --- | --- |
| Researcher | A local `SKILL.md` and ordered proposal skills, composed from Wiki evidence or a [reviewed AutoSkills draft](autoskills.md) | The proposal guidance and skill order for this project |
| Generator | The mapping from a diagnosed difficulty to a design intervention | Only the generator policy, tested through two pairs of offspring |
| Feedback on the generator | How the next generator candidate uses results of earlier generator contests | A choice of what to repair, how to derive it and when to try unused interventions |

The [mutation library](../forge_mutation.py) can construct an intermediate quantity, recode the state, transfer a relation from another field, derive an operation from a separating prediction or trace delayed learning. A new draft can reuse a recognized parent's design move. It keeps the base proposal skills and leads with the selected skills. A prior observation motivates a design hypothesis. It cannot establish that this hypothesis is correct.

The [selector](../forge_policy.py) stores separate credits for each diagnosis. Start with the diagnosis order. Skip the immediately preceding operation. A win moves an operation up two ranking positions, a decisive loss down two. A tie has zero credit. A decisive selector result also updates the opposing primary operation. A failed selector change proposes switching between ranking by credit and preferring interventions with no trials. A researcher tie can also motivate trying an untested operation. These changes remain candidates until tested. Reusing an unchanged policy that produces an identical offspring consumes no batch.

### Learning which design step to change

A failed mechanism may be original but make the same prediction as its rival. Forge can ask for a boundary where their predictions exchange order. If that approach fails, it can work backward from an observation that would reverse the conclusion. Other edits address a missing consequence, a disguised old method or a learning window. Each edit replaces the exploratory instruction. It never appends an entire old conversation.

For each diagnosis, an axis accumulates a deficit when it loses votes. The increment is the negative of the weaker panel's vote margin divided by its task count, with accumulated deficits floored at zero. An unresolved vote contributes nothing. A downstream regression does not identify an axis. Forge targets the largest deficit, breaking equal deficits in the order originality, prediction, importance and feasibility. It compares direct and inverse derivations by their earlier net wins divided by one plus the number of trials, preferring an untried option on a tie. A trial changes several things at once, so this heuristic proposes a change without identifying the cause of a loss.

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
  04/
    g.md
    h.md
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

Set `lesson` to the selected local ID. Repeat `--lesson` to supply more than one observation. A researcher trial reserves one batch. A selector trial reserves the next two together. Abandonment never refunds either. For an initial researcher, a selector and a separate confirmation of the next researcher, plan for at least four batches.

```bash
python3 forge.py evolve propose "$p" r1 --lesson "$lesson" --auto
python3 forge.py evolve open "$p" r1 --holdouts "$vault"
```

- `--auto` proposes a researcher first. After a resolved non-win or a recorded regression for the same diagnosis, it proposes a generator comparison. A retained generator can then choose the next researcher. Unresolved votes and stale independent trials earn no credit.
- Without a switch, test a researcher directly. `--meta` specifically requests a generator comparison. It needs relevant prior outcomes and different offspring. `--autoskills NAME` uses a separately staged local draft. Those trials are outside the credit model for built-in operators.
- Inspect the proposal in `evolution/versions/r1/candidate/SKILL.md`. For a selector, the second pair is under `evolution/versions/r1/transfer/`. The trial journal records the source, policy, parent versions and expected change. Do not edit an arm after reservation.

For a selector comparison, Forge finds a shared alternative starting point using the first eligible move in diagnosis order outside the parent and primary moves. Both selectors extend that same design. Their four generated skills must be distinct. A duplicate pair or insufficient batches stops the proposal before any question is released. The `primary-` and `transfer-` task directories identify the two comparisons. All four skills are fixed before either group opens.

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

The challenger must win the combined originality and prediction vote on a strict majority of tasks. A split vote on these two criteria counts as zero. No axis may have more losses than wins across the batch. Unknown mechanism identity or any `none` blocks retention and credit. For selectors, `score.panels` reports each comparison independently. Both must pass. A split preserves the incumbent. This provisional decision rule carries no statistical significance guarantee. Use a new name and new questions for the next round.

The CLI checks dispatched bytes, answer lengths in whitespace-delimited words, packet hashes, labels, quotes, ballots and prior evidence. It cannot verify author identity, tool use, actual token spend, independence, honesty of judgments or novelty. Use a separate evaluator and retain independent copies of the manifest and judgments. The local journal detects accidental changes, but a user with full write access could recreate it.

## Borrow a selector from another project

Suppose a project on forecasting found a better way to construct separating predictions. Try that approach on a different project with the same diagnosed difficulty.

```bash
python3 forge.py evolve propose "$p" external --lesson "$lesson" --from-project ../forecasting
python3 forge.py evolve open "$p" external --holdouts "$vault"
```

Use the same blind and decision commands with `external`. The two projects must use the same mode, model label and answer budget. The most recent active source selector matching the diagnosis supplies a candidate ranking, exploration preference and design edit. No answers, essays or votes are copied into author briefs. The target still tests both pairs locally. If it retains the selector, run a separate researcher comparison on fresh questions.

The local journal records the source path, decision ID and question digests. Keep the source available. The check follows earlier transfers, revalidates supporting evidence and rejects overlapping normalized questions, including unused source questions. A source withdrawal blocks dependent guidance at the next verification. Use `evolve status` and roll back dependent changes newest first. This check cannot detect paraphrases. Review the actual domain separation independently.

A [matched archive replay](replay.md) runs outside project journals. It cannot activate a researcher or supply an eligible source selector.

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
