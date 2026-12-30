"""Keep opted-in decisions separate from the workspace's historical coverage."""

from collections import Counter, defaultdict

from forge_usage_baseline import baseline
from forge_usage_impact import summarize
from forge_usage_sources import policy_id


def _rate(n, total):
    return n / total if total else None


def _references(rows):
    counts = Counter(rows)
    return dict(
        pairs=sum(counts.values()),
        **{k: counts[k] for k in ("read", "adopt", "reject", "defer", "unclassified")},
    )


def _followups(groups):
    """Do not give extra votes to repeated cases, or mix different questions."""
    buckets = {k: Counter() for k in ("changed", "unchanged", "mixed")}
    for observations in groups.values():
        arms = {arm for arm, _ in observations}
        group = buckets[next(iter(arms)) if len(arms) == 1 else "mixed"]
        values = {value for _, value in observations}
        if True in values:
            group["recurrences"] += 1
        if True in values or None not in values:
            group["checked"] += 1
        else:
            group["unknown"] += 1
    return {
        arm: dict(
            recurrences=v["recurrences"],
            checked=v["checked"],
            unknown=v["unknown"],
            rate=_rate(v["recurrences"], v["checked"]),
        )
        for arm, v in buckets.items()
    }


def _prospective(view, cases, excluded):
    phases, channels, manual, feedback, detected = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    groups = defaultdict(list)
    kinds = defaultdict(list)
    policies = defaultdict(
        lambda: dict(returned_cases=0, adopted_cases=0, linked_adoptions=0)
    )
    manual_recurrence, audits = Counter(), Counter()
    pairs, peer, policy = [], [], []
    waiting = {"lookup": [], "decision": [], "outcome": []}
    changed = returns = empty = skipped = linked = 0
    changed_with_peer = changed_with_policy = 0
    for name, case in sorted(cases.items()):
        phase = case["phase"]
        phases[phase] += 1
        if phase != "followed_up":
            waiting[
                dict(started="lookup", collecting="decision", decided="outcome")[phase]
            ].append(name)
        for event in case["lookups"]:
            channels[event["channel"]] += 1
            returns += len(event["refs"])
            empty += not event["refs"]
            skipped += event["skipped"]
        choices = case.get("decision", {}).get("choices", {})
        # The same advice may surface as both a policy and an exported lesson.
        seen, adopted_policies = set(), set()
        from_peer = False
        for ref, meta in case["refs"].items():
            choice = choices.get(ref, "unclassified")
            kind = ref.split(":", 1)[0]
            kinds[kind].append(choice)
            pairs.append(choice)
            if meta["peer"]:
                peer.append(choice)
                from_peer |= choice == "adopt"
            if kind in ("policy", "lesson"):
                policy.append(choice)
                key = policy_id(view, ref)
                if key:
                    seen.add(key)
                    if choice == "adopt":
                        adopted_policies.add(key)
        for key in seen:
            policies[key]["returned_cases"] += 1
            policies[key]["adopted_cases"] += int(key in adopted_policies)
        changed_with_policy += bool(adopted_policies)
        changed_with_peer += from_peer
        adopted = "adopt" in choices.values()
        changed += adopted
        outcome = case.get("outcome")
        if not outcome:
            continue
        if "run" not in outcome:
            manual[outcome["feedback"]] += 1
            manual_recurrence[
                {True: "yes", False: "no", None: "unknown"}[outcome["recurrence"]]
            ] += 1
            continue
        linked += 1
        audits[outcome["audit"]] += 1
        for key in adopted_policies:
            policies[key]["linked_adoptions"] += 1
        group = (outcome["study"], case["start"]["tag"])
        groups[group].append(
            ("changed" if adopted else "unchanged", outcome["recurrence"])
        )
        feedback[outcome["feedback"]] += 1
        if outcome["recurrence"] is True:
            detected[outcome["detected_at"] or "unknown"] += 1

    decisions = phases["decided"] + phases["followed_up"]
    return dict(
        cases=len(cases),
        phases={
            p: phases[p] for p in ("started", "collecting", "decided", "followed_up")
        },
        excluded=excluded,
        waiting=waiting,
        lookups=dict(
            calls=sum(channels.values()),
            by_channel=dict(channels),
            without_eligible_refs=empty,
            returns=returns,
            skipped=skipped,
        ),
        references=dict(
            all=_references(pairs),
            peer=_references(peer),
            policy_or_export=_references(policy),
            by_policy=dict(policies),
            by_kind={k: _references(v) for k, v in kinds.items()},
        ),
        decisions=dict(
            recorded=decisions,
            changed=changed,
            changed_with_peer=changed_with_peer,
            changed_with_policy=changed_with_policy,
            unchanged=decisions - changed,
            change_rate=_rate(changed, decisions),
            awaiting_outcome=phases["decided"],
        ),
        outcomes=dict(
            manual_cases=sum(manual.values()),
            manual_feedback=dict(manual),
            manual_recurrence=dict(manual_recurrence),
            linked_cases=linked,
            linked_audits=dict(audits),
            linked_feedback=dict(feedback),
            linked_detection=dict(detected),
            study_tags=len(groups),
            recurrence=_followups(groups),
            by_tag={
                tag: _followups(
                    {key: values for key, values in groups.items() if key[1] == tag}
                )
                for tag in sorted({k[1] for k in groups})
            },
        ),
        scope=(
            "Opt-in cases for this view only. One reference per case and ID. "
            "Changes require a cited alternative and are self-reported. "
            "Recurrence uses linked study/tag pairs with observed outcomes. "
            "Rates are descriptive. No causal effect or independence is established."
        ),
    )


def report(view, valid, excluded):
    index = view.overview()
    index["awaiting_archive"] = sorted(
        k
        for k in view.registered
        if view.state["runs"][k]["status"] == "completed"
        and view.nodes["run:" + k]["status"] == "current"
        and view.trace_data["runs"][k]["audit"] in ("PASS", "WARN")
        and not view.nodes["run:" + k].get("archived")
    )
    return dict(
        actor=view.actor,
        board_revision=index["board_revision"],
        snapshot_sha256=view.digest,
        prospective=_prospective(view, valid, excluded),
        memory=index,
        team=baseline(view),
        impact=summarize(view),
    )


def lines(result):
    current = result["prospective"]
    lookup, refs, choices, follow = (
        current[k] for k in ("lookups", "references", "decisions", "outcomes")
    )
    yield f"Usage · {result['actor'] or 'solo'} · board {result['board_revision']}"
    yield (
        f"Opt-in cases {current['cases']} · retracted {current['excluded']['retracted']} · "
        f"recheck {current['excluded']['recheck']}"
    )
    yield (
        f"Lookups {lookup['calls']} · returns {lookup['returns']} · "
        f"case/source pairs {refs['all']['pairs']} · unclassified {refs['all']['unclassified']}"
    )
    yield (
        f"Documented changes {choices['changed']} · decisions {choices['recorded']} · "
        f"with peer sources {choices['changed_with_peer']} · with policy advice {choices['changed_with_policy']}"
    )
    yield (
        f"Follow-ups · linked {follow['linked_cases']} · manual {follow['manual_cases']} · "
        f"missing {choices['awaiting_outcome']}"
    )
    for action, names in current["waiting"].items():
        if names:
            yield f"Awaiting {action} · " + ", ".join(names)
    for arm, row in follow["recurrence"].items():
        if row["checked"] or row["unknown"]:
            ratio = (
                f"{row['recurrences']}/{row['checked']}"
                if row["checked"]
                else "unknown"
            )
            yield f"Study/tag recurrence · {arm} · observed {ratio} · unknown {row['unknown']}"
    index = result["memory"]
    yield (
        f"Memory · Wiki cards {index['wiki_cards']} · archived {index['archived']} · "
        f"awaiting archive {len(index['awaiting_archive'])} · rechecks {sum(index['recheck'].values())}"
    )
    team = result["team"]
    if team["available"]:
        receipts = team["receipts"]["research"]
        stage = team["evolution"]
        summary = result["impact"]
        yield (
            f"Existing research notices · visible {receipts['visible']} · "
            f"acknowledged {receipts['acknowledged']} · adopted {receipts['adopted']}"
        )
        yield (
            f"Policies {stage['candidates']} · replay batches {stage['replay']['scored']} · "
            f"holdout {stage['holdout']['scored']} · shadow {stage['shadow']['scored']} · retained {stage['stages']['retained']}"
        )
        yield (
            f"Historical process records · completed {summary['completed_runs']} · studies {summary['studies']}"
            f" · runs with reminder feedback {summary['reminder_runs']}"
        )
        for tag, row in summary["recurrence"].items():
            yield (
                f"  {tag} · recurring {row['events']} · checked {row['checked']} · "
                f"unknown {row['unknown']} · no reminder feedback {summary['reminders'][tag].get('unknown', 0)}"
            )
        for gap in team["gaps"]:
            yield "  " + gap
    else:
        yield team["reason"] + " Select a member with --as for team coverage."
    yield current["scope"]
