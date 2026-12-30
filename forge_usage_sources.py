"""Translate opt-in results to visible reference IDs and reproducible fingerprints."""

import os
from pathlib import Path

from forge_evidence import _digest
from forge_lineage import build
from forge_team_shared import signature


def workspace(root=None, actor=None, catalog=None):
    root = Path(root or os.getenv("FORGE_WORKSPACE", ".")).expanduser()
    catalog = catalog or os.getenv("FORGE_MEMORY_CATALOG")
    if not catalog and (root / "papers/catalog.json").is_file():
        catalog = "papers/catalog.json"
    return build(root, actor, catalog)


def check_library(view, library, memory):
    if (
        not library
        or Path(library).expanduser().absolute() / "catalog.json" != view.catalog
    ):
        raise ValueError("Use the workspace catalog for --record")
    if (
        memory
        and Path(memory).expanduser().absolute()
        != view.root / ".forge-local/readings.json"
    ):
        raise ValueError("Use the workspace reading snapshot for --record")


def _node(view, key):
    node = view.nodes.get(key)
    if not node or node.get("status") in {
        "withdrawn",
        "quarantined",
        "recheck",
        "refuted",
        "reserved",
        "failed",
        "rolled_back",
        "rejected",
    }:
        return None
    return node


def _file_hash(view, path):
    if view.access.status_before_read({"source": path}) != "current":
        raise ValueError("Research source is unavailable")
    return signature(view.root, path)


def fingerprint(view, key):
    """Bind to current content, not to a board revision or a moving result rank."""
    node = _node(view, key)
    if node is None:
        return None
    category, name = key.split(":", 1)
    detail = None
    if category == "event":
        detail = view.access.events[name]
    elif category == "run" and name in view.registered:
        detail = [
            view.state["runs"][name]["plan_sha256"],
            view.trace_data["runs"].get(name, {}).get("digests"),
        ]
    elif category in ("version", "statement"):
        version = name.split("#", 1)[0]
        detail = view.state["papers"][version]["sha256"]
    elif category == "policy":
        detail = view.state["field_policies"][name]["fingerprint"]
    elif category == "paper":
        detail = view.books.get(name)
    elif category in ("idea", "exp", "claim", "lesson") and node.get("source"):
        detail = _file_hash(view, node["source"])
    elif category == "decision":
        # The view checked the exact frozen prefix, permitting later appends.
        detail = view.decisions[node["source"]][1][: node["line"]]
        detail = _digest(b"".join(detail).decode("utf-8"))
    return _digest([key, node, detail])


def policy_id(view, key):
    if key.startswith("policy:"):
        return key
    if key.startswith("lesson:"):
        return next(
            (
                e["source"]
                for e in view.edges
                if e["relation"] == "exported_as" and e["target"] == key
            ),
            None,
        )
    return None


def can_adopt(view, project, key):
    """Do not turn viewing a proposal, old export or team notice into activation."""
    node = _node(view, key)
    if node is None or node.get("scope") == "reference":
        return False
    policy = policy_id(view, key)
    if key.startswith("lesson:") and not policy:
        return False
    if policy:
        record = view.state["field_policies"][policy.split(":", 1)[1]]
        return (
            record["actor"] == view.actor
            and record["project"] == project
            and view.nodes[policy]["status"] == "retained"
        )
    return True


def current(view, key, record):
    digest = fingerprint(view, key)
    if not digest or digest != record["fingerprint"]:
        return False
    if "pdf_sha256" in record:
        if not view.annotations.get(key, set()).issuperset(
            record.get("annotations", ())
        ):
            return False
        book = view.books.get(key.split(":", 1)[1], {})
        if book.get("sha256") != record["pdf_sha256"] or not book.get("pdf"):
            return False
        return (
            view.access.status(dict(source=book["pdf"], sha256=book["sha256"]))
            == "current"
        )
    return True


def _peer(view, key):
    kind, name = key.split(":", 1)
    row = None
    if kind == "event":
        row = view.access.events[name]
    if kind == "run" and name in view.registered:
        row = view.state["runs"][name]
    if kind in ("version", "statement"):
        row = view.state["papers"][name.split("#", 1)[0]]
    if kind == "policy":
        row = view.state["field_policies"][name]
    return bool(view.actor and row and view.actor != row["actor"])


def collect(view, keys, *, pdfs=None):
    """Only references in the returned result. Never log search text or excerpts."""
    result = {}
    skipped = 0
    for key in dict.fromkeys(keys):
        digest = fingerprint(view, key)
        if not digest:
            skipped += 1
            continue
        record = dict(fingerprint=digest, peer=_peer(view, key))
        if pdfs and key in pdfs:
            record.update(pdfs[key])
            if not current(view, key, record):
                raise ValueError("Returned PDF is unavailable or has changed")
        result[key] = record
    return dict(refs=result, skipped=skipped)


def papers(view, report):
    keys, pdfs = [], {}
    for item in report.get("papers", []):
        key = "paper:" + item["arxiv"]
        book = view.books.get(item["arxiv"], {})
        if (
            not book
            or book.get("title") != item["title"]
            or book.get("pdf") != item["pdf"]
            or book.get("sha256") != item["sha256"]
        ):
            raise ValueError("Use the same local catalog for lookup and recording")
        keys.append(key)
        pages = {p["page"] for p in item["passages"]}
        pages.update(p["page"] for p in item.get("evidence", {}).values())
        pdfs[key] = dict(pdf_sha256=item["sha256"], pages=sorted(pages))
    for item in report.get("metadata_only", []):
        book = view.books.get(item["arxiv"], {})
        if book.get("pdf") or book.get("title") != item["title"]:
            raise ValueError("Returned metadata is unavailable or changed")
        keys.append("paper:" + item["arxiv"])
    memory = report.get("memory", {})
    for item in memory.get("readings", []):
        for card in (item, *item.get("also_read", [])):
            key = "reading:" + card["source"]
            if card.get("sha256") != view.nodes.get(key, {}).get("sha256"):
                raise ValueError("Returned reading is unavailable or changed")
            keys.append(key)
    for item in memory.get("lessons", []):
        key = view.reports.get(item["source"])
        if not key or item.get("sha256") != view.nodes[key].get("sha256"):
            raise ValueError("Returned archive is unavailable or changed")
        keys.append(key)
    annotations = list(memory.get("checked_pages", []))
    for pair in memory.get("comparisons", []):
        annotations.extend((pair["left"], pair["right"]))
    for annotation in annotations:
        key = "paper:" + annotation["paper"]
        item = pdfs.setdefault(key, dict(pdf_sha256=annotation["pdf_sha256"], pages=[]))
        digest = _digest(annotation)
        if (
            digest not in view.annotations.get(key, ())
            or item["pdf_sha256"] != annotation["pdf_sha256"]
        ):
            raise ValueError("Returned page or comparison is unavailable or changed")
        item["pages"] = sorted(set(item["pages"]) | {annotation["page"]})
        item.setdefault("annotations", []).append(digest)
        keys.append(key)
    return collect(view, keys, pdfs=pdfs)


def team(view, report, action, as_json):
    keys = []
    if action in ("board", "inbox"):
        if action == "board" and (
            report["actor"] != view.actor
            or report["revision"] != view.state["revision"]
        ):
            raise ValueError(
                "Use the same member and current team revision to record a step"
            )
        pending = report["pending"]
        if action == "board" and not as_json:
            # Mirrors forge_team_view.lines. Totals and IDs in audit footnotes
            # do not count as an exposure to a finding.
            pending = pending[-6:]
        keys.extend("event:" + item["id"] for item in pending)
        keys.extend(
            "policy:" + item["id"] for item in report.get("design_guidance", [])
        )
    elif action == "policies":
        keys.extend("policy:" + p["id"] for p in report.get("policies", [report]))
    elif action == "lessons":
        keys.extend("policy:" + p["id"] for p in report.get("indexed", []))
        keys.extend("run:" + x["run"] for x in report["observations"] if x.get("run"))
    else:
        raise ValueError("Record a team board, inbox, policies or lessons lookup")
    return collect(view, keys)


def step_sources(view, shared, local, as_json):
    if local and "papers" in local:
        check_library(
            view,
            os.getenv("FORGE_PAPERS"),
            os.getenv("FORGE_PAPER_MEMORY") if "memory" in local else None,
        )
    items = papers(view, local or {})
    if shared:
        peer = team(view, shared, "board", as_json)
        items["refs"].update(peer["refs"])
        items["skipped"] += peer["skipped"]
    return items
