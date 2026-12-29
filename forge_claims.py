"""Trace numbered statements to individual audit findings without editing a paper."""

from hashlib import sha256
import json
from pathlib import Path
import re
from unicodedata import category, normalize

from forge_team_shared import label, now, relative, signature, visible

AUDIT = "EXPERIMENT_AUDIT.json"
REPORT = "CLAIMS_FROM_RESULTS.md"
RESULTS = "aris-results.json"
SUPPORT = re.compile(
    r"(?m)^(?:原主张支持度|Claim support)\s*`(yes|partial|no|unclear)`"
)
RESTART = re.compile(r"(?m)^## (?:重启条件|Restart)[^\n]*\n+([^#\n][^\n]*)")


def add_commands(actions):
    actions.add_parser("claims", help="Trace visible drafts to frozen audit findings")
    link = actions.add_parser(
        "link-claim", help="Index a numbered statement against specific audit IDs"
    )
    link.set_defaults(write=True)
    link.add_argument("version")
    link.add_argument("--claim", required=True, type=int)
    link.add_argument("--run", required=True)
    link.add_argument(
        "--part",
        action="append",
        required=True,
        help="Finding key or exact label, or overall for a report without findings",
    )


def _part_key(name, legacy):
    """Keep existing IDs. Derive other keys from the label alone, never its position."""
    if not legacy:
        try:
            return label(name)
        except ValueError:
            pass
    return ("text-" if legacy else "part-") + sha256(name.encode("utf-8")).hexdigest()


def _parts(data):
    rows = data.get("claims", [])
    if not isinstance(rows, list):
        raise ValueError("Invalid claim list")
    legacy = all(isinstance(item, str) for item in rows)
    parts, labels = {}, {}
    used = {"overall"}
    for item in rows:
        if legacy:
            name, impact = item, "unassessed"
        elif isinstance(item, dict):
            name, impact = item.get("id"), item.get("impact")
        else:
            raise ValueError("Invalid audit finding")
        if (
            not isinstance(name, str)
            or not name.strip()
            or any(not c.isprintable() and category(c) != "Zs" for c in name)
            or not isinstance(impact, str)
            or not impact.strip()
            or not impact.isprintable()
        ):
            raise ValueError("Missing or invalid finding label or impact")
        key = _part_key(name, legacy)
        # Both forms are valid CLI selectors. Reject aliases that could name
        # another finding, including an explicit ID matching a generated key.
        aliases = {key, normalize("NFC", " ".join(name.split()))}
        if used & aliases:
            raise ValueError("Ambiguous audit finding")
        used.update(aliases)
        parts[key] = impact.strip()
        labels[key] = name
    return parts, labels, list(parts) if legacy else []


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate field in evidence record")
    return result


def findings(root, directory):
    """Read short reports once. Hash the bytes actually interpreted."""
    row = dict(
        audit="unknown",
        support="unknown",
        parts={},
        part_labels={},
        legacy_parts=[],
        digests={},
        issues=[],
    )
    audited = {}
    bound = set()
    for name in (AUDIT, REPORT, RESULTS):
        path = Path(directory) / name
        if not (root / path).exists() and not (root / path).is_symlink():
            continue
        try:
            src = relative(root, path)
            if not src.is_file() or src.is_relative_to(root / ".forge-local"):
                raise ValueError("Unusable input")
            limit = (8 if name == RESULTS else 1) << 20
            with src.open("rb") as handle:
                raw = handle.read(limit + 1)
            if not raw or len(raw) > limit:
                raise ValueError("Invalid report size")
            row["digests"][name] = sha256(raw).hexdigest()
            if name == REPORT:
                text = raw.decode("utf-8")
                matches = SUPPORT.findall(text)
                if len(matches) != 1:
                    raise ValueError("Missing or conflicting support")
                row["support"] = matches[0]
                match = RESTART.search(text)
                if match:
                    row["restart"] = match[1][:500]
                continue
            data = json.loads(raw, object_pairs_hook=_unique)
            if name == RESULTS:
                if not isinstance(data, dict) or not data:
                    raise ValueError("No result manifest")
                continue
            if not isinstance(data, dict) or data.get("verdict") not in (
                "PASS",
                "WARN",
                "FAIL",
            ):
                raise ValueError("Unknown verdict")
            row["audit"] = data["verdict"]
            row["acceptance"] = data.get("acceptance_status", "unknown")
            row["review_complete"] = data.get("review_scope_complete") is True
            row["independence"] = data.get("review_independence", "unknown")
            overall = str(data.get("overall_verdict", row["audit"])).upper()
            if (
                data.get("review_scope_complete") is False
                or str(data.get("integrity_status", "")).strip().lower() == "fail"
                or str(row["acceptance"]).strip().lower() == "rejected"
                or overall != row["audit"]
            ):
                row["issues"].append("audit incomplete, conflicting or failed")
            audited = data.get("audited_input_hashes", {})
            row["parts"], row["part_labels"], row["legacy_parts"] = _parts(data)
        except (ValueError, OSError, RecursionError):
            row["issues"].append("unreadable or ambiguous " + name)
    if not isinstance(audited, dict):
        row["issues"].append("invalid audited input manifest")
    else:
        for name in ("aris-plan.json", RESULTS):
            key = str(Path(directory) / name)
            refs = {name, key} & audited.keys()
            if refs:
                try:
                    digest = row["digests"].get(name) or signature(root, key)
                    if any(
                        str(audited[k]).removeprefix("sha256:") != digest for k in refs
                    ):
                        raise ValueError("Mismatch")
                    bound.add(name)
                except (ValueError, OSError):
                    row["issues"].append("audit digest mismatch " + name)
    row["audit_bound"] = len(bound) == 2
    return row


def assessment(row, part):
    """The status refers to the tested hypothesis, never the prose of a draft."""
    if (
        row["issues"]
        or row["status"] in ("withdrawn", "failed")
        or row["audit"] == "FAIL"
    ):
        return "recheck"
    if (
        row["status"] != "completed"
        or row["audit"] == "unknown"
        or row["support"] == "unknown"
        or (part == "overall" and row["parts"])
    ):
        return "unassessed"
    impact = (
        row["parts"].get(part)
        if part != "overall"
        else {"yes": "supported", "partial": "partial", "no": "unsupported"}.get(
            row["support"]
        )
    )
    if impact in ("supported", "partial") and (
        row["support"] not in ("yes", "partial") or RESULTS not in row["digests"]
    ):
        return "recheck"
    if impact == "supported":
        if (
            row["audit"] != "PASS"
            or row.get("acceptance") != "accepted"
            or not row.get("review_complete")
            or not row["audit_bound"]
            or row.get("independence") not in ("cross-family", "independent")
        ):
            return "provisional"
        return "supported"
    if impact in ("unsupported", "refuted", "partial", "needs_qualifier"):
        return impact
    return "unassessed"


def inspect_run(root, state, key):
    from forge_team_runs import _changed, evidence_warnings

    run = state["runs"][key]
    directory = str(Path(run["plan"]).parent)
    row = findings(root, directory)
    row.update(
        actor=run["actor"],
        status=run["status"],
        directory=directory,
        warnings=evidence_warnings(root, state, key),
    )
    if _changed(root, run) or any(
        item.startswith("Replication source") for item in row["warnings"]
    ):
        row["issues"].append("registered inputs changed")
    row["assessments"] = {
        part: assessment(row, part) for part in row["parts"] or ["overall"]
    }
    return row


def attach(root, state, actor, version, claim, run, parts, *, origin="member"):
    from forge_manuscripts import _paper

    paper = _paper(state, actor, version)
    if paper["actor"] != actor or not 1 <= claim <= len(paper["claims"]):
        raise ValueError("Choose a numbered claim in your own manuscript")
    if run not in state["runs"] or not visible(state, actor, state["runs"][run]):
        raise ValueError("Choose a visible registered run")
    row = inspect_run(root, state, run)
    if (
        row["issues"]
        or row["audit"] == "FAIL"
        or row["status"] != "completed"
        or not {AUDIT, REPORT, RESULTS} <= row["digests"].keys()
    ):
        raise ValueError(
            "Expected a completed run with unchanged plan, results, audit and claim report"
        )
    aliases = {name: key for key, name in row["part_labels"].items()}
    parts = [aliases.get(p, p) for p in parts or []]
    if (
        not parts
        or len(set(parts)) != len(parts)
        or not set(parts) <= row["assessments"].keys()
    ):
        raise ValueError(
            "Choose distinct finding keys or labels, or overall only for reports without findings"
        )
    for path, digest in row["digests"].items():
        if signature(root, Path(row["directory"]) / path) != digest:
            raise ValueError("Run reports changed during indexing")
    entry = dict(
        version=version,
        claim=claim,
        run=run,
        parts=parts,
        created=now(),
        origin=origin,
        actor=actor,
        scope="integration"
        if state["members"][actor]["mode"] == "integration"
        else "independent",
        manuscript_sha256=paper["sha256"],
        plan_sha256=state["runs"][run]["plan_sha256"],
        digests=row["digests"],
    )
    state.setdefault("claim_links", []).append(entry)
    return entry


def ledger(root, state, actor, *, include_run=None, include_version=None):
    """Apply optional key predicates after visibility checks and before reading files."""
    from forge_manuscripts import accessible
    from forge_evidence import _digest

    selected = {
        key: run
        for key, run in state["runs"].items()
        if visible(state, actor, run) and (include_run is None or include_run(key))
    }
    # A replication check can follow the source run and read its inputs.
    # In a restricted view, a filtered source must appear unavailable.
    view = state if include_run is None else dict(state, runs=selected)
    runs = {key: inspect_run(root, view, key) for key in selected}
    papers = {}
    drift = {}
    for key, p in state["papers"].items():
        if not accessible(state, actor, key):
            continue
        if include_version is not None and not include_version(key):
            continue
        papers[key] = [
            dict(claim=i, text=text, links=[]) for i, text in enumerate(p["claims"], 1)
        ]
        for f in p["files"].values():
            if "path" not in f:
                continue
            try:
                if signature(root, f["path"]) == f["sha256"]:
                    continue
            except (ValueError, OSError):
                pass
            drift.setdefault(key, []).append(f["path"])
    # Re-indexing a given statement/run supersedes its previous mapping as a unit.
    # Check visibility after selecting the latest mapping so an older one never resurfaces.
    latest = {
        (e["version"], e["claim"], e["run"]): e for e in state.get("claim_links", [])
    }
    for (version, number, key), entry in latest.items():
        if version not in papers or key not in runs or not visible(state, actor, entry):
            continue
        row = runs[key]
        paper = state["papers"][version]
        if not 1 <= number <= len(papers[version]):
            continue
        stale = (
            entry["digests"] != row["digests"]
            or entry["plan_sha256"] != state["runs"][key]["plan_sha256"]
            or entry["manuscript_sha256"] != paper["sha256"]
            or paper["sha256"]
            != _digest({k: v for k, v in paper.items() if k != "sha256"})
        )
        if stale:
            row["stale_claim_links"] = True
        parts = {
            p: "recheck" if stale else row["assessments"].get(p, "recheck")
            for p in entry["parts"]
        }
        papers[version][number - 1]["links"].append(
            dict(run=key, parts=parts, stale=stale, origin=entry["origin"])
        )
    return dict(runs=runs, papers=papers, working_files_changed=drift)
