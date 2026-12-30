"""Aggregate existing records in a scoped lineage view without opening any files."""

from collections import Counter
import re

from forge_claims import AUDIT, REPORT, RESULTS
from forge_field import STORE


_DECISIONS = ("read", "adopted", "deferred", "rejected")
_REVIEW = {"recheck", "review", "warning", "withdrawn", "refuted", "quarantined"}
_STAGES = (
    "proposed",
    "holdout_pending",
    "holdout_passed",
    "shadow_pending",
    "ready",
    "retained",
    "rejected",
    "rolled_back",
    "recheck",
)


def _rate(count, total):
    return count / total if total else None


def _events(view):
    """Index authors and categories only after filtering by the visible graph."""
    events = {}
    for key, node in view.nodes.items():
        if not key.startswith("event:"):
            continue
        event = view.access.events[key.removeprefix("event:")]
        versions = event.get("versions") or (
            [event["version"]] if event.get("version") else []
        )
        if any("version:" + version not in view.nodes for version in versions):
            continue
        kind = node["kind"]
        if versions or kind == "snapshot":
            group = "manuscript"
        elif kind in ("progress", "files", "run"):
            group = "progress"
        elif kind in ("finding", "hypothesis", "design", "literature", "method"):
            group = "research"
        else:
            group = "other"
        events[key] = (event["actor"], group)
    return events


def _receipts(view, events):
    mine = view.state.get("receipts", {}).get(view.actor, {})
    groups = {
        k: Counter() for k in ("all", "progress", "research", "manuscript", "other")
    }
    decisions = {}
    for key, (owner, group) in events.items():
        if owner == view.actor:
            continue
        name = key.removeprefix("event:")
        decision = "unacknowledged"
        if name in mine:
            row = mine[name]
            value = row.get("decision") if isinstance(row, dict) else None
            decision = value if value in _DECISIONS else "invalid"
        decisions[key] = decision
        for counts in (groups["all"], groups[group]):
            counts["visible"] += 1
            counts[decision] += 1
            if view.nodes[key]["status"] in _REVIEW:
                counts["needs_review"] += 1
                counts["adopted_needs_review"] += decision == "adopted"

    def summary(counts):
        n = sum(counts[d] for d in _DECISIONS)
        fields = (
            *_DECISIONS,
            "visible",
            "unacknowledged",
            "invalid",
            "needs_review",
            "adopted_needs_review",
        )
        return dict(
            {k: counts[k] for k in fields},
            acknowledged=n,
            response_rate=_rate(n, counts["visible"]),
            adoption_rate=_rate(counts["adopted"], n),
        )

    return {k: summary(v) for k, v in groups.items()}, decisions


def _links(view, events, decisions):
    owners = {k: owner for k, (owner, _) in events.items()}
    owners.update({"run:" + k: view.state["runs"][k]["actor"] for k in view.registered})
    statements = Counter()
    for key, node in view.nodes.items():
        if key.startswith("version:"):
            owners[key] = view.state["papers"][key.removeprefix("version:")]["actor"]
        if key.startswith("statement:"):
            statements[node["status"]] += 1
    for edge in view.edges:
        if edge["relation"] == "contains":
            owners[edge["target"]] = owners[edge["source"]]

    types = dict(
        depends_on="dependencies",
        cites="citations",
        uses="statement_runs",
        recheck="statement_runs",
    )
    totals = {
        name: dict(
            total=0, cross_member=0, by_actor_from_peer=0, cross_member_needs_review=0
        )
        for name in types.values()
    }
    # Count each direct pair once even if a source was specified repeatedly.
    pairs = {
        (e["source"], e["target"], types[e["relation"]])
        for e in view.edges
        if e["relation"] in types
    }
    referenced = set()
    for source, target, name in pairs:
        if source not in owners or target not in owners:
            continue
        group = totals[name]
        group["total"] += 1
        if owners[source] == owners[target]:
            continue
        group["cross_member"] += 1
        if any(view.nodes[k]["status"] in _REVIEW for k in (source, target)):
            group["cross_member_needs_review"] += 1
        if owners[source] == view.actor:
            group["by_actor_from_peer"] += 1
            if target in events:
                referenced.add(target)
    adopted = {k for k, d in decisions.items() if d == "adopted"}
    research = {k for k in decisions if events[k][1] == "research"}
    return dict(
        **totals,
        statements=dict(
            total=sum(statements.values()),
            **{k: statements[k] for k in ("linked", "unlinked", "review", "recheck")},
        ),
        peer_events_referenced=len(referenced),
        peer_research_events_referenced=len(research & referenced),
        adopted_with_reference=len(adopted & referenced),
        adopted_without_reference=len(adopted - referenced),
        adopted_research_without_reference=len((research & adopted) - referenced),
        referenced_without_receipt=sum(
            decisions[k] == "unacknowledged" for k in referenced
        ),
    )


def _digest(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


def _runs(view):
    rows = {k: view.state["runs"][k] for k in view.registered}
    structured = {
        k for k, row in rows.items() if _digest(row.get("feasibility_sha256"))
    }
    completed = {k for k, row in rows.items() if row["status"] == "completed"}
    audits = Counter()
    current = bundles = 0
    for name in completed:
        node = view.nodes["run:" + name]
        if node["status"] != "current":
            audits["FAIL" if node["status"] == "quarantined" else "excluded"] += 1
            continue
        current += 1
        report = view.trace_data["runs"][name]
        audits[report["audit"]] += 1
        if (
            report["audit"] == "PASS"
            and {AUDIT, REPORT, RESULTS} <= report["digests"].keys()
        ):
            bundles += 1
    return dict(
        registered=len(rows),
        completed=len(completed),
        current_completed=current,
        completed_audits={
            k: audits[k] for k in ("PASS", "WARN", "FAIL", "unknown", "excluded")
        },
        passed_with_reports=bundles,
        overlap_pairs=sum(e["relation"] == "overlaps" for e in view.edges),
        feasibility=dict(
            structured=len(structured),
            unrecorded=len(rows) - len(structured),
            rate=_rate(len(structured), len(rows)),
            imported_structured=sum(bool(rows[k].get("imported")) for k in structured),
        ),
    )


def _evolution(view):
    stages = {k: v["status"] for k, v in view.nodes.items() if k.startswith("policy:")}
    counts = Counter(stages.values())
    sources = {
        e["source"]: e["target"].removeprefix("run:")
        for e in view.edges
        if e["relation"] == "learned_from"
    }
    runs = set(sources.values())
    identity = {k: view.state["runs"][k].get("fingerprint") for k in runs}
    known = {k: v for k, v in identity.items() if _digest(v)}

    def experiments(keys):
        return len({known[sources[k]] for k in keys if sources.get(k) in known})

    def phase(name):
        # A score entry records grading activity only. Never read its contents,
        # frozen cases, outcomes, reviewer notes or the evidence paths.
        scored = set()
        for key, stage in stages.items():
            if stage == "recheck":
                continue
            row = view.state[STORE][key.removeprefix("policy:")]
            if "score" in row["trials"].get(name, {}):
                scored.add(key)
        return dict(
            scored=len(scored),
            pending=counts[name + "_pending"],
            terminal_scores=sum(
                stages[k] in ("rejected", "rolled_back") for k in scored
            ),
            source_experiments=experiments(scored),
        )

    return dict(
        candidates=len(stages),
        stages={k: counts[k] for k in _STAGES},
        source_runs=len(runs),
        source_experiments=experiments(stages),
        sources_without_fingerprint=len(runs) - len(known),
        replay=phase("replay"),
        holdout=phase("holdout"),
        shadow=phase("shadow"),
        retained_experiments=experiments(
            k for k, s in stages.items() if s == "retained"
        ),
    )


def _gaps(receipts, links, runs, evolution):
    if receipts["research"]["unacknowledged"]:
        yield "Review research notices in team inbox before recording a response."
    if links["adopted_research_without_reference"]:
        yield "Check research adoptions against direct dependencies and manuscript citations."
    if links["statements"]["total"] != links["statements"]["linked"]:
        yield "Inspect missing or disputed statement links with team claims."
    if runs["feasibility"]["unrecorded"]:
        yield "Include structured feasibility checks in future plans when pilot evidence is available."
    stages = evolution["stages"]
    if stages["recheck"] or receipts["all"]["adopted_needs_review"]:
        yield "Recheck changed or withdrawn sources before reuse."
    if stages["proposed"]:
        yield "For a prospective test, freeze a separate holdout. Historical replay is diagnostic only."
    if stages["holdout_passed"]:
        yield "Freeze shadow predictions on fresh projects before observing outcomes."
    if stages["holdout_pending"] or stages["shadow_pending"]:
        yield "A different visible member must assess pending comparisons independently."
    if stages["ready"]:
        yield "Review both comparisons before deciding whether to retain a design reminder."


def baseline(view):
    """Return JSON-safe counts from forge_lineage.build(). No actor means no team data."""
    if not view.actor:
        return dict(available=False, reason="No team member selected.", gaps=[])
    events = _events(view)
    receipts, decisions = _receipts(view, events)
    links = _links(view, events, decisions)
    runs = _runs(view)
    evolution = _evolution(view)
    return dict(
        available=True,
        receipts=receipts,
        links=links,
        runs=runs,
        evolution=evolution,
        gaps=list(_gaps(receipts, links, runs, evolution)),
        scope=(
            "Response rate uses visible peer events. Adoption rate uses valid responses "
            "by this member and reflects self-report. Visibility does not establish display. "
            "Direct links include records needing review. Registration digests can include "
            "imports. Scores count recorded batches excluding rechecks. Source experiments "
            "count distinct recorded fingerprints. Independence and impact remain unverified."
        ),
    )
