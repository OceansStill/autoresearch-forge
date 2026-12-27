---
name: phenomena-connect
description: Compare LLM phenomena across Atlas entries, identify shared diagnostics and conflicting explanations, and find an observation that can separate them.
---

# Compare phenomena

From this installed skill directory use `python3 ../../scripts/atlas.py atlas connect ID [ID ...]`. With one ID inspect incoming and outgoing links. With several, compare the selected entries, shared methods, source URLs and related controls. To read a linked section use the same command prefix with `show 'diagnostics.md#retain'` or its actual reference. Read the named revision locally. Preserve missing links and source gaps.

A directed reference is a reading path. A shared paper can describe different tasks. Compare the model, training history, input, unit of analysis, layer or recurrence boundary and outcome. Identify where differing definitions resolve an apparent contradiction. If a conflict survives, state the rival accounts, their incompatible predictions under matched conditions and what could settle the question. Consider whether the same observable could arise from two different mechanisms.

For example, unchanged accuracy can conceal simultaneous gains and losses. Pair examples before interpreting a trajectory. Check whether an observed return persists in the original space before attributing a function to it.

If a project note is requested, use `python3 forge.py atlas connect ID ID --save-to PROJECT` from the Forge checkout. Write original hypotheses separately. Keep the public Atlas read-only.
