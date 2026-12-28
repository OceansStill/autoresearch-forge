"""Learn which design intervention to try. The judge and retention rule stay fixed."""

from forge_comparison import AXES


def select(policy, diagnosis, previous):
    """Prefer the diagnosis prior, adjusted only by evidence on this signal."""
    ranking = diagnosis["ranking"]
    credit = policy["credit"].get(diagnosis["signal"], {})
    # A revision should explore a different operation from its immediate parent.
    candidates = [op for op in ranking if op != previous]
    if policy["explore"].get(diagnosis["signal"]):
        candidates = [op for op in candidates if op not in credit] or candidates
    return min(candidates, key=lambda op: ranking.index(op) - 2 * credit.get(op, 0))


def adapt(policy, completed, signal):
    """Propose a contextual credit update. No held-out answers enter the generator."""
    scores = dict(policy["credit"].get(signal, {}))
    explore = policy["explore"].get(signal, False)
    used = []
    prior = set(policy["used"])
    for trial, result in completed:
        name = trial["name"]
        if name in prior or trial["diagnosis"]["signal"] != signal:
            continue
        if trial.get("autoskills") or result["unresolved"]:
            continue
        # A tie records exposure but earns no positive or negative credit.
        delta = int(result["retain"]) - int(
            result["reverse"] or result.get("regression", False)
        )
        ops = [trial["candidate"]["operator"]]
        if trial["kind"] == "meta":
            # A failed update proposes switching how future mutations are chosen.
            # This switch itself must win a fresh comparison before it can be used.
            tested = trial["policy"]["explore"].get(signal, False)
            explore = tested if result["retain"] else not tested
            if not result.get("regression"):
                ops.append(trial["control"]["operator"])
        elif not delta:
            # No ranking evidence. Try a different search order in the next comparison.
            explore = True
        for op, reward in zip(ops, (delta, -delta)):
            scores[op] = scores.get(op, 0) + reward
        used.append(name)
    if not used:
        raise ValueError("Need new resolved trials on this diagnosis before adapting")
    return {
        "generation": policy["generation"] + 1,
        "credit": {**policy["credit"], signal: scores},
        "explore": {**policy["explore"], signal: explore},
        "used": [*policy["used"], *used],
    }


def judge(rows, challenger, incumbent):
    """A task casts at most one creative vote. Ties never count as evidence of gain."""
    balance = dict.fromkeys(AXES, 0)
    votes = []
    unresolved = []
    for task, row in rows.items():
        outcomes = row["outcomes"]
        if row["distinct_mechanisms"] is None or "none" in outcomes.values():
            unresolved.append(task)
        margin = {}
        for key in balance:
            choice = outcomes[key]
            diff = {challenger: 1, incumbent: -1, "none": 0, "tie": 0}[choice]
            margin[key] = diff
            balance[key] += diff
        votes.append(margin["originality"] + margin["prediction"])

    def passes(sign):
        return (
            len(rows) >= 2
            and not unresolved
            and 2 * sum(v * sign > 0 for v in votes) > len(rows)
            and all(v * sign >= 0 for v in balance.values())
        )

    return dict(
        retain=passes(1),
        reverse=passes(-1),
        creative_votes=votes,
        balance=balance,
        unresolved=unresolved,
        metric="Provisional paired judgments on proposals only. Research gains are unverified.",
    )
