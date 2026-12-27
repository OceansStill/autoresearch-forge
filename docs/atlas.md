# Forge Atlas

Suppose two readouts have equal accuracy. Count wrong-to-right and right-to-wrong transitions on the same examples. A zero net change permits both counts to be large. If you also see a moving hidden state, check whether apparent returns persist outside a projection and whether a targeted perturbation affects behavior. These are different questions. Neither observation establishes that further computation is useless.

The [Atlas](https://github.com/OceansStill/llm-phenomena-atlas) indexes published observations and their limits. Forge reads one Git revision at a time. Your Research Wiki keeps selected references and your own research decisions locally.

## Get a snapshot

Run the following commands from the Forge checkout. Python and Git are sufficient for the reader. You can search without building the marketplace. For the Codex skills, follow the [installation guide](../README.md#build-and-install) and include `codex plugin add forge-atlas@autoresearch-forge`.

```bash
python3 forge.py atlas fetch
python3 forge.py atlas check
python3 forge.py atlas list
python3 forge.py atlas search "循环次数增加后准确率没有提高"
python3 forge.py atlas search "Huginn" --json
python3 forge.py atlas show latent-overthinking
python3 forge.py atlas show 'diagnostics.md#retain'
python3 forge.py atlas show 'open-questions.md#trajectory'
python3 forge.py atlas browse atlas.html
```

Open the new HTML file in a browser. Filter by topic, follow a related observation or download its Markdown note. The page contains the public index and reading notes. The browser contacts external sources only when you open their links. Keep exported materials local and check the terms of the underlying sources before sharing.

The default [snapshot](https://github.com/OceansStill/llm-phenomena-atlas/tree/082dfd947e4a6d970684adcde3083bd5eb058208) contains 66 entries, 98 directed references and 82 links to 16 diagnostics. The CSV links to 71 distinct papers. The separate bibliography has 79 papers and technical reports. The reader also indexes six open questions, seven differential diagnoses and four relationship sections. These counts describe the pinned revision.

`atlas fetch` stores a bare repository under `$XDG_CACHE_HOME/autoresearch-forge/atlas/COMMIT`, using `~/.cache` by default. It requests only a public commit from the fixed repository. Other Atlas commands read locally. A missing snapshot yields setup instructions. No research question is sent to GitHub.

To use an existing checkout offline, point Forge at a **Git repository** containing the selected commit. Uncommitted files and the current working branch do not affect the result.

```bash
export FORGE_ATLAS_REPO=/path/to/llm-phenomena-atlas
export FORGE_ATLAS_REVISION=082dfd947e4a6d970684adcde3083bd5eb058208
python3 forge.py atlas check
```

A command's `--repo` and `--revision` take precedence over the environment. Use the environment for `step` and `doctor`. To cache another compatible public commit, unset `FORGE_ATLAS_REPO`, set `FORGE_ATLAS_REVISION` to its full SHA and run `atlas fetch`. The reader checks CSV fields, anchored entry paths, diagnostics, cited paper URLs and guide references. A structurally valid link does not verify a paper's conclusion.

## Compare phenomena

```bash
python3 forge.py atlas connect latent-orbits
python3 forge.py atlas connect latent-orbits latent-overthinking cyclic-fixed-points --json
python3 forge.py atlas show 'differential-diagnosis.md#loop'
```

A single entry exposes incoming and outgoing references. Multiple IDs show direct edges **among the selected entries**, shared diagnostics and cited works. Each suggested guide lists the matching references in `via`. Entries without a direct edge can still share a measurement. A citation, shared method or matching term alone cannot establish causality.

Search ranks local word matches, short Chinese character sequences and selected synonyms. Use a model name, measurement term or exact entry ID to refine results. A missing match does not rule out related work. Review the primary paper separately before claiming novelty or generality.

## Use the mechanism workflow

After building, use a new project directory. These commands create only local planning and reading materials.

```bash
python3 forge.py init ../plateau --workflow mechanism --question "Which answers change across iterations when aggregate accuracy stays flat?"
python3 forge.py step ../plateau directions --json
python3 forge.py doctor ../plateau --stage directions
python3 forge.py atlas connect latent-overthinking latent-orbits cyclic-fixed-points --save-to ../plateau
python3 forge.py step ../plateau evidence
python3 forge.py step ../plateau proposal
python3 forge.py evidence list ../plateau
```

1. `phenomena-search` starts with the observation. `step` shows up to four local leads when this skill is selected. Compare the object of study, task and evidence scope.
2. `phenomena-connect` helps identify the comparison that can resolve a disagreement. For a plateau, pair individual examples at the same exits. Endpoint retention leaves intermediate changes unresolved. To study reuse, test whether later computation depends on the retained state.
3. `phenomena-to-mechanism` links a proposed operation to a changing state, a prediction and an alternative account. A trajectory visible in two dimensions could disappear in the full space. Even a genuine return could have no effect on the output. A matched perturbation can separate these claims.

The skills guide scientific analysis. The CLI supplies evidence references and plans. It cannot establish a new causal mechanism, read every cited paper or run an experiment by selecting a step.

The optional `--save-to` writes a reference note to `research-wiki/atlas/` and a `reading_only` record in `research-wiki/forge/`. The note includes the revision, selected observations, limits and original paper links. Repeating the same save for the same question reuses the note. Editing the question or saved note makes the reference stale. Keep hypotheses and experimental results in separate handoffs. Atlas notes cannot trigger the repeated-failure rule or count as measured evidence.

## Move from an explanation to a method

If a mechanism predicts that a different computation would help, an architecture study can test the operation. A prediction about the learning dynamics can motivate an optimizer study. Record the proposed transfer, the strongest simpler rival and the training horizon at which the predictions should diverge. A frozen intervention leaves that training claim open.

Choose an explicit replan when you want to switch templates. Review custom selections first. The reading record follows the same question, while earlier handoffs are preserved and marked for review.

```bash
python3 forge.py replan ../plateau --workflow architecture --through design
python3 forge.py step ../plateau design
```

Use `--workflow optimizer` for a learning-rule study. Both paths end at design in this example. See [matched training](training.md) for separately authorized execution.

For LLM questions, the architecture, optimizer and general presets also select Atlas search and comparison when relevant. Check the plan before adding either skill. To develop a method from a fixed problem, see [independent Idea Spark runs](spark.md). For other plans, these are examples of individual assignments.

| Template | Option | Purpose |
| --- | --- | --- |
| `architecture` | `--add evidence=forge-atlas:phenomena-connect` | Compare structural bottlenecks and controls. |
| `optimizer` | `--add evidence=forge-atlas:phenomena-search` | Find evidence on optimization and stability. |
| `theory` | `--add proposal=forge-atlas:phenomena-to-mechanism` | Identify the assumptions linking a pattern to a claim. |
| `improvement` | `--add evidence=forge-atlas:phenomena-connect` | Separate confounded symptoms. |
| `general` | `--add directions=forge-atlas:phenomena-search` | Start from an empirical puzzle. |
| `campaign` | `--add design=forge-atlas:phenomena-connect` | Choose secondary diagnostics without changing the primary metric. |

An existing v3.2 project keeps its original plan. To opt into the new defaults for an existing mechanism study, review the current scope before running `replan PROJECT --workflow mechanism` with the desired `--through` endpoint. Forge has no public Atlas write command. Any proposed public addition needs separate evidence review and publication.
