"""Generate scoped follow-up questions. Never infer observed effects from notices."""

from itertools import combinations
from collections import defaultdict

from forge_team_shared import relative, visible
from forge_rivals import analyze, load_spec


def add_commands(actions):
    parser = actions.add_parser(
        "synthesize", help="Find cross-project questions and missing controls"
    )
    parser.add_argument(
        "--spec", help="Workspace-relative JSON design with source runs and predictions"
    )


def _design(root, value, runs, events, risks):
    path = relative(root, value)
    spec = load_spec(path)
    if not isinstance(spec, dict) or spec.keys() - {
        "question",
        "runs",
        "events",
        "predictions",
        "focal",
    }:
        raise ValueError(
            "Supply proposed predictions only. Use rivals check for measured observations"
        )
    question = spec.get("question")
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Provide a cross-project question")
    owners = set()
    sources = {}
    for key, table in [("runs", runs), ("events", events)]:
        ids = spec.get(key, [])
        if not isinstance(ids, list) or not all(
            isinstance(x, str) and x in table for x in ids
        ):
            raise ValueError("Unknown or unavailable design sources")
        sources[key] = list(dict.fromkeys(ids))
        owners.update(table[x]["actor"] for x in ids)
    if len(owners) < 2:
        raise ValueError("Reference at least two visible contributors")
    checks = analyze({k: spec[k] for k in ("predictions", "focal") if k in spec})
    return dict(
        question=question,
        sources=sources,
        owners=sorted(owners),
        role="design_only",
        recheck_events=[key for key in sources["events"] if key in risks],
        recheck_runs=[
            key
            for key in sources["runs"]
            if runs[key]["issues"]
            or runs[key].get("stale_claim_links")
            or runs[key]["status"] != "completed"
            or any(v != "supported" for v in runs[key]["assessments"].values())
        ],
        tests=checks,
    )


def _prompts(runs):
    """Only propose replications and tests. Never pool evidence across branches."""
    grouped = defaultdict(list)
    for key, row in runs.items():
        if (
            row["status"] != "completed"
            or row["audit"] == "FAIL"
            or row["issues"]
            or row.get("stale_claim_links")
        ):
            continue
        for part, result in row["assessments"].items():
            if result in (
                "supported",
                "provisional",
                "unsupported",
                "partial",
                "refuted",
            ):
                grouped[row["actor"]].append(dict(run=key, part=part, status=result))
    prompts = []
    for left, right in combinations(sorted(grouped), 2):
        count = len(prompts)
        for source, target in ((left, right), (right, left)):
            positive = [
                i
                for i in grouped[source]
                if i["status"] in ("supported", "provisional")
            ]
            unresolved = [
                i
                for i in grouped[target]
                if i["status"] in ("partial", "unsupported", "refuted")
            ]
            if positive and unresolved:
                prompts.append(
                    dict(
                        actors=[source, target],
                        observations=positive,
                        unresolved=unresolved,
                        question="Can the recorded response occur while the other endpoint fails on the same unit?",
                        control="Define both endpoints before testing. Match the readout and compare a negative control on fresh units.",
                    )
                )
        if len(prompts) == count:
            prompts.append(
                dict(
                    actors=[left, right],
                    records=grouped[left] + grouped[right],
                    question="Do these tests share a measurable endpoint and a valid positive control?",
                    control="Check task, model, sample and endpoint compatibility before proposing a paired replication.",
                )
            )
    return prompts


def synthesize(root, state, actor, spec=None):
    from forge_team_view import audit

    report = audit(root, state, actor)
    claims = report["claims"]
    runs = claims["runs"]
    events = {e["id"]: e for e in state["events"] if visible(state, actor, e)}
    # Expose original IDs, never manufacture dependencies from similar wording.
    connections = []
    for key, e in events.items():
        deps = e.get("depends", [])
        if not deps or not all(d in events for d in deps):
            continue
        if all(events[d]["actor"] == e["actor"] for d in deps):
            continue
        links = []
        for d in deps:
            source = events[d]
            category = "record"
            if source["kind"] in (
                "progress",
                "files",
                "run",
                "review",
                "snapshot",
                "decision",
            ):
                category = "notice"
            elif (
                source["kind"] in ("hypothesis", "design")
                or source["status"] == "hypothesis"
            ):
                category = "proposal"
            elif source.get("run") in runs:
                category = "run_linked"
            links.append(
                dict(
                    event=d,
                    actor=source["actor"],
                    kind=category,
                    run=source.get("run"),
                    status=source["status"],
                    recheck=report["events"].get(d, []),
                )
            )
        connections.append(
            dict(
                event=key,
                actor=e["actor"],
                status=e["status"],
                text=e["text"],
                recheck=report["events"].get(key, []),
                links=links,
            )
        )
    result = dict(
        revision=state["revision"],
        role="questions_only",
        connections=connections,
        questions=_prompts(runs),
        shared_samples=report["shared_samples"],
        runs={
            key: {k: v for k, v in row.items() if k not in ("digests", "parts")}
            for key, row in runs.items()
        },
        unlinked={
            v: [s["claim"] for s in statements if not s["links"]]
            for v, statements in claims["papers"].items()
            if any(not s["links"] for s in statements)
        },
    )
    if spec:
        result["design"] = _design(root, spec, runs, events, report["events"])
    return result
