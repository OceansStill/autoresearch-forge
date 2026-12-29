"""Local, bounded learning from completed experiments. No execution privileges."""

import forge_field_trials as trials
from forge_feasibility import KINDS
from forge_team_identity import digest
from forge_team_shared import label, now, relative, visible

STORE = "field_policies"


def add_commands(actions):
    def command(name, help_text, *, write=False, policy=False):
        cmd = actions.add_parser(name, help=help_text)
        cmd.set_defaults(field_action=True, write=write)
        if policy:
            cmd.add_argument("policy")
        return cmd

    cmd = command("lessons", "Extract process observations without changing the board")
    cmd.add_argument("--run")
    cmd.add_argument("--pilot-plan")
    cmd = command(
        "learn-run", "Freeze candidate checks from an audited run", write=True
    )
    cmd.add_argument("run")
    cmd.add_argument("--project", required=True)
    cmd.add_argument("--pilot-plan")
    cmd = command("policies", "Inspect candidate checks and their evaluation history")
    cmd.add_argument("policy", nargs="?")
    command(
        "export-lesson",
        "Register this process candidate with the project's evolve workflow",
        policy=True,
    )
    cmd = command(
        "replay-policy",
        "Measure historical cases without promotion",
        write=True,
        policy=True,
    )
    cmd.add_argument("--cases", required=True)
    cmd.add_argument("--outcomes", required=True)
    cmd = command(
        "freeze-policy",
        "Commit predictions without reading outcomes",
        write=True,
        policy=True,
    )
    cmd.add_argument("--phase", choices=("holdout", "shadow"), required=True)
    cmd.add_argument("--cases", required=True)
    cmd.add_argument(
        "--commitment", help="SHA-256 of the evaluator's unopened holdout outcome file"
    )
    cmd = command(
        "score-policy",
        "Score an already frozen comparison from a peer account",
        write=True,
        policy=True,
    )
    cmd.add_argument("--outcomes", required=True)
    command(
        "retain-policy",
        "Enable a twice-tested design reminder for its project",
        write=True,
        policy=True,
    )
    command(
        "revise-policy",
        "Propose a conservative variant after additional false alarms",
        write=True,
        policy=True,
    )
    cmd = command(
        "rollback-policy",
        "Withdraw a check, retaining the record and spent cases",
        write=True,
        policy=True,
    )
    cmd.add_argument("--reason", required=True)


def _scan(root, state, actor, run, plan, rules):
    from forge_field_extract import scan

    if plan and not run:
        raise ValueError("Associate a historical pilot with one registered run")
    return scan(root, state, actor, run_id=run, pilot_plan=plan, sample_rules=rules)


def _summary(row):
    return {
        k: v
        for k, v in row.items()
        if k not in ("digests", "sample_keys", "legacy_keys")
    }


def _candidate(rows, project, rule, plan, rules, parent=None):
    parts = [
        row
        for row in rows
        if row["rule"] == rule
        and row["status"] == "eligible"
        and row["audit"] == "PASS"
    ]
    if not parts or rule not in KINDS:
        raise ValueError("An eligible process finding from a passing audit is required")

    def combine(key):
        return " ".join(dict.fromkeys(item[key] for item in parts))

    row = parts[0]
    source = dict(
        actor=row["actor"],
        project=project,
        run=row["run"],
        rule=rule,
        before=combine("before"),
        after=combine("after"),
        scope=combine("scope"),
        pilot_plan=plan,
        sample_rules=rules,
        protocol=trials.protocol(),
        digests={k: v for item in parts for k, v in item["digests"].items()},
        sample_keys=sorted({k for item in parts for k in item["sample_keys"]}),
    )
    source.update(variant="point", parent=None)
    if parent is not None:
        source.update(
            variant="interval", parent=parent["id"], parent_seal=parent["seal"]
        )
        source["after"] += (
            " Add a flag only if the entire pilot interval misses the limit. Keep all existing preflight decisions."
        )
    fingerprint = digest(source)
    return dict(source, id=rule + "-" + fingerprint[:16], fingerprint=fingerprint)


def _seal(record):
    return digest({k: v for k, v in record.items() if k != "seal"})


def _allowed(state, actor, record):
    return bool(
        record
        and record["run"] in state["runs"]
        and visible(state, actor, dict(actor=record["actor"], scope=record["sharing"]))
        and visible(state, actor, state["runs"][record["run"]])
    )


def _lookup(state, actor, key):
    record = state.get(STORE, {}).get(label(key))
    if not _allowed(state, actor, record):
        raise ValueError("Unknown or unavailable policy")
    return record


def _project(root, state, actor, name):
    folder = relative(root, name)
    key = folder.relative_to(root).as_posix()
    if not folder.is_dir() or key not in state["members"][actor]["projects"]:
        raise ValueError("Choose a registered project of the source owner")
    return key


def learn(root, state, actor, run, project, plan=None, rules=None):
    """One candidate per type of failed check. References stay local."""
    project = _project(root, state, actor, project)
    if state["runs"].get(run, {}).get("actor") != actor:
        raise ValueError("Only the run owner can index this experiment")
    if plan:
        plan = relative(root, plan).relative_to(root).as_posix()
    rows = _scan(root, state, actor, run, plan, rules)
    ids = []
    for rule in KINDS:
        if not any(
            r["rule"] == rule and r["status"] == "eligible" and r["audit"] == "PASS"
            for r in rows
        ):
            continue
        source = _candidate(rows, project, rule, plan, rules)
        trials.verify_files(root, source["digests"])
        key = source["id"]
        ids.append(key)
        if key in state.get(STORE, {}):
            continue
        trials.check_development(
            state, source["sample_keys"], source["digests"].values()
        )
        private = (
            state["members"][actor]["mode"] == "independent"
            or state["runs"][run]["scope"] == "independent"
        )
        record = dict(
            source,
            sharing="independent" if private else "collaborative",
            created=now(),
            trials={},
        )
        record["seal"] = _seal(record)
        state.setdefault(STORE, {})[key] = record
    return dict(
        run=run,
        observations=[_summary(r) for r in rows],
        policies=ids,
        scope="Process candidates only. No review, manuscript, plan or compute setting changed.",
    )


def current_candidate(root, state, actor, id):
    """Revalidate before every export, grading decision or application."""
    record = _lookup(state, actor, id)
    status = trials.verdict(record)
    if status in ("rolled_back", "rejected"):
        raise ValueError("This policy has been withdrawn or rejected")
    if record["seal"] != _seal(record) or record["id"] != id:
        raise ValueError("Policy record changed")
    owner = record["actor"]
    project = _project(root, state, owner, record["project"])
    rows = _scan(
        root, state, owner, record["run"], record["pilot_plan"], record["sample_rules"]
    )
    parent = None
    if record["parent"]:
        parent = _lookup(state, actor, record["parent"])
        _validate_parent(root, parent)
    expected = _candidate(
        rows,
        project,
        record["rule"],
        record["pilot_plan"],
        record["sample_rules"],
        parent,
    )
    if any(digest(record.get(k)) != digest(v) for k, v in expected.items()):
        raise ValueError("Process source or evaluation protocol changed")
    trials.verify_files(root, record["digests"])
    trials.verify_trials(root, record)
    return {
        **{
            k: record[k]
            for k in (
                "id",
                "actor",
                "project",
                "run",
                "rule",
                "before",
                "after",
                "scope",
                "fingerprint",
            )
        },
        "status": status,
    }


def _validate_parent(root, record):
    if (
        record["variant"] != "point"
        or trials.verdict(record) != "rejected"
        or record["seal"] != _seal(record)
    ):
        raise ValueError("A revision needs a rejected original policy")
    failed = next(
        t["score"]
        for phase, t in record["trials"].items()
        if phase != "replay" and not t["score"]["passed"]
    )
    if (
        failed["candidate"]["fp"] <= failed["baseline"]["fp"]
        or "Unresolved design outcomes" in failed["reasons"]
    ):
        raise ValueError(
            "Only resolved additional false alarms support an interval variant"
        )
    trials.verify_trials(root, record)


def _revise(root, state, actor, record):
    _validate_parent(root, record)
    rows = _scan(
        root, state, actor, record["run"], record["pilot_plan"], record["sample_rules"]
    )
    args = (
        rows,
        record["project"],
        record["rule"],
        record["pilot_plan"],
        record["sample_rules"],
    )
    if _candidate(*args)["fingerprint"] != record["fingerprint"]:
        raise ValueError("Original source changed")
    child = _candidate(*args, parent=record)
    key = child["id"]
    if key in state[STORE]:
        raise ValueError("This revision already exists")
    private = state["members"][actor]["mode"] == "independent"
    revision = dict(
        child,
        sharing="independent" if private else record["sharing"],
        created=now(),
        trials={},
    )
    revision["seal"] = _seal(revision)
    state[STORE][key] = revision
    return _view(root, state, actor, revision, True)


def _review(root, state, actor, record):
    status = trials.verdict(record)
    if status not in ("rolled_back", "rejected"):
        try:
            current_candidate(root, state, actor, record["id"])
        except (OSError, ValueError, KeyError, TypeError):
            return "recheck"
    return status


def _view(root, state, actor, record, details=False):
    result = {
        k: record[k] for k in ("id", "actor", "project", "run", "rule", "created")
    }
    result["status"] = _review(root, state, actor, record)
    result.update(variant=record["variant"], parent=record["parent"])
    if details:
        if result["status"] != "recheck":
            result.update(
                {k: record[k] for k in ("before", "after", "scope", "fingerprint")}
            )
        result["trials"] = {
            phase: dict(
                opened=trial["opened"],
                count=len(trial["frozen"]["cases"]),
                predictions_sha256=digest(trial["frozen"]),
                score=trial.get("score"),
            )
            for phase, trial in record["trials"].items()
        }
        result["rollback"] = record.get("rollback")
    return result


def design_advice(root, state, actor, project):
    """Only a surviving, verified policy can advise the source project's owner."""
    guidance = {}
    for key, record in state.get(STORE, {}).items():
        if (
            record["project"] != project
            or record["actor"] != actor
            or trials.verdict(record) != "retained"
        ):
            continue
        try:
            candidate = current_candidate(root, state, actor, key)
        except (ValueError, OSError, TypeError, KeyError):
            continue
        guidance[candidate["rule"]] = dict(
            id=key,
            rule=candidate["rule"],
            guidance=candidate["after"],
            scope="Design suggestion only. Recheck applicability and measure independent pilot units.",
        )
    return list(guidance.values())


def _feedback(state, actor, rule):
    """Surface earlier decision errors on the next round without changing the grader."""
    decisions = []
    for item in state.get(STORE, {}).values():
        if item["rule"] != rule or not _allowed(state, actor, item):
            continue
        if trials.verdict(item) not in ("rejected", "rolled_back"):
            continue
        reasons = [
            reason
            for phase, t in item["trials"].items()
            if phase != "replay"
            for reason in t.get("score", {}).get("reasons", [])
        ]
        decisions.append(
            dict(policy=item["id"], outcome=trials.verdict(item), reasons=reasons)
        )
    return decisions


def run(args, root, state, actor):
    action = args.action
    rules = getattr(args, "sample_rules", None)
    if action == "lessons":
        rows = _scan(root, state, actor, args.run, args.pilot_plan, rules)
        return dict(
            observations=[_summary(row) for row in rows],
            indexed=[
                _view(root, state, actor, r)
                for r in state.get(STORE, {}).values()
                if _allowed(state, actor, r)
                and (args.run is None or args.run == r["run"])
            ],
            prior_decisions={k: p for k in KINDS if (p := _feedback(state, actor, k))},
        )
    if action == "learn-run":
        return learn(root, state, actor, args.run, args.project, args.pilot_plan, rules)
    if action == "policies":
        if args.policy:
            return _view(root, state, actor, _lookup(state, actor, args.policy), True)
        return dict(
            policies=[
                _view(root, state, actor, item)
                for item in state.get(STORE, {}).values()
                if _allowed(state, actor, item)
            ]
        )
    record = _lookup(state, actor, args.policy)
    if action != "score-policy" and actor != record["actor"]:
        raise ValueError("Only the policy owner can manage this candidate")
    if action == "revise-policy":
        return _revise(root, state, actor, record)
    if action == "rollback-policy":
        reason = args.reason.strip()
        if (
            not reason
            or len(reason) > 1000
            or record.get("rollback")
            or record.get("seal") != _seal(record)
        ):
            raise ValueError(
                "Choose an intact active record and provide a short reason"
            )
        record["rollback"] = dict(time=now(), reason=reason)
        result = {}
    else:
        candidate = current_candidate(root, state, actor, args.policy)
        if action == "export-lesson":
            from forge_lesson_bridge import export_lesson

            return export_lesson(root, state, actor, candidate)
        if action == "replay-policy":
            result = trials.replay(root, state, record, args.cases, args.outcomes)
        elif action == "freeze-policy":
            result = trials.freeze(
                root, state, record, args.phase, args.cases, args.commitment
            )
        elif action == "score-policy":
            result = trials.score(root, state, record, actor, args.outcomes)
        elif action == "retain-policy":
            if candidate["status"] != "ready":
                raise ValueError(
                    "Pass a holdout and an independent project shadow first"
                )
            record["retained"] = now()
            result = dict(scope="Advisory guidance for the owner's design step only")
        else:
            raise ValueError("Unknown field action")
    record["seal"] = _seal(record)
    return dict(result, policy=args.policy, status=trials.verdict(record))
