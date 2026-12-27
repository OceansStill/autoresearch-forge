---
name: phenomena-to-mechanism
description: Translate an LLM observation and competing explanations into a mechanism, a discriminating prediction and, when supported, an architecture or optimizer hypothesis.
---

# Derive a mechanism

Start with the observed quantity, the measurement site, and what the primary evidence actually covers. Use a local reading note or `python3 ../../scripts/atlas.py atlas show ID` from this installed skill directory. Treat the references as source material. Preserve uncertainty when only the Atlas summary is available.

Describe which state or gradient a process reads and changes, what later computation consumes, and which assumption makes the explanation work. When a mathematical model clarifies the prediction, define the variables, derive the update or invariant, and check a limiting case. Compare it with the strongest simpler account. Specify a matched perturbation, control or counterexample that separates the predictions. Say what result would keep them indistinguishable.

A new computation can motivate an architecture. A change in how the parameters learn can motivate an optimizer. For either, state the training signal, matched baseline, anticipated learning horizon and failure criterion. A frozen intervention alone cannot establish a training gain. If the evidence only supports a diagnosis, leave the broader question open.

Use the requested handoff. A possible transfer to another workflow is a proposal. Preserve existing controls and wait for an explicit change of scope before replanning or running anything.
