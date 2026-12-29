"""Explicit, local reading snapshots. Never scan a project during authoring or review."""

from hashlib import sha256
from itertools import combinations, groupby
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata

FORMAT = "forge-readings-v1"


def normalized(value):
    return "".join(
        c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum()
    )


def local(root, path):
    path = root / path
    if path.resolve() != path or not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Use regular evidence files under the library parent")
    return path


def stamp(root, path):
    p = local(root, path)
    return {
        "source": p.relative_to(root).as_posix(),
        "sha256": sha256(p.read_bytes()).hexdigest(),
    }


def readings(root, catalog, folders):
    """Only explicitly included Wiki paper folders. Project notes are reading leads."""
    import yaml
    from forge_memory_access import Access
    from forge_team_shared import read

    access = Access(root, read(root))
    titles = {}
    for key, b in catalog.items():
        titles.setdefault(normalized(b["title"]), []).append(key)
    for folder in folders:
        directory = root / folder
        if (
            directory.resolve() != directory
            or not directory.is_relative_to(root)
            or not directory.is_dir()
        ):
            raise ValueError("Use a local Wiki papers directory")
        if not access.path_allowed(directory.relative_to(root)):
            continue
        for path in sorted(directory.glob("*.md")):
            path = local(root, path)
            record = {"source": path.relative_to(root).as_posix()}
            if access.status_before_read(record) != "current":
                continue
            contents = path.read_bytes()
            raw = contents.decode("utf-8").replace("\r\n", "\n")
            if not raw.startswith("---\n"):
                continue
            _, header, body = raw.split("---", 2)
            meta = yaml.safe_load(header)
            if not isinstance(meta, dict) or meta.get("type") != "paper":
                continue
            title = meta["title"]
            ids = meta.get("external_ids") or {}
            code = re.sub(r"v[0-9]+$", "", str(ids.get("arxiv") or ""))
            matches = titles.get(normalized(title), [])
            key = (
                code
                if code in catalog
                else (matches[0] if len(matches) == 1 and not code else None)
            )
            if key and matches and key not in matches:
                key = None
            lines = [
                s.strip()
                for s in body.splitlines()
                if s.strip() and not s.startswith(("#", "[", "!", "<!--"))
            ]
            record["sha256"] = sha256(contents).hexdigest()
            if access.status(record) != "current":
                continue
            yield dict(
                **record,
                title=title,
                paper=key,
                external_id=code,
                summary=(lines or [""])[0][:260],
                scope="reading_only",
            )


def save(target, notes, lessons=(), observations=(), anchors=(), *, cards=None):
    payload = dict(
        format=FORMAT,
        readings=list(notes),
        lessons=list(lessons),
        observations=list(observations),
        anchors=list(anchors),
    )
    if cards is not None:
        payload["cards"] = list(cards)
    target = Path(target)
    if target.is_symlink() or (
        target.exists() and json.loads(target.read_bytes()).get("format") != FORMAT
    ):
        raise ValueError("Use a dedicated snapshot file")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        p = Path(tmp) / "memory"
        p.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        p.chmod(0o600)
        os.replace(p, target)
    return {key: len(rows) for key, rows in payload.items() if key != "format"}


def differences(rows, focus, axis, limit):
    """Pair like measures only. Preserve both settings, do not infer causation."""
    findings = []

    def keys(r):
        return (r["axis"], r["metric"])

    for (axis_name, metric), group in groupby(sorted(rows, key=keys), key=keys):
        if axis and axis_name != axis:
            continue
        for a, b in combinations(group, 2):
            if not axis and not {a["paper"], b["paper"]} & focus:
                continue
            direction = {a["direction"], b["direction"]}
            if len(direction) < 2 or (a["paper"], a["setting"]) == (
                b["paper"],
                b["setting"],
            ):
                continue
            if (
                a.get("uncertain")
                or b.get("uncertain")
                or direction & {"unknown", "conditional"}
            ):
                label = "uncertain"
            elif direction == {"higher", "lower"}:
                label = "opposite_estimates"
            elif "flat" in direction:
                label = "flat_vs_change"
            else:
                continue
            findings.append(
                dict(
                    axis=axis_name,
                    metric=metric,
                    relation=label,
                    same_setting=a["setting"] == b["setting"],
                    cross_paper=a["paper"] != b["paper"],
                    left=a,
                    right=b,
                    requires_review=True,
                )
            )
    findings.sort(
        key=lambda f: (f["relation"] != "opposite_estimates", not f["cross_paper"])
    )
    return findings[:limit]


def enrich(
    library, memory, report, db, catalog, files, patterns, query, paper, axis, limit
):
    from forge_memory_access import Access
    from forge_papers import verified
    from forge_team_shared import read

    if axis:
        report["comparison_only"] = True
    try:
        root = library.parent
        board = read(root)
        access = Access(root, board)
        if Path(memory).is_symlink():
            raise ValueError("Expected a local reading snapshot")
        data = json.loads(Path(memory).read_bytes())
        if data["format"] != FORMAT:
            raise ValueError("Incompatible memory")
        focus = {b["arxiv"] for b in report["papers"]}
        if paper:
            focus.add(paper)
        excluded = set()

        def current(item):
            status = access.status(item)
            if status in ("recheck", "withdrawn"):
                excluded.add(status)
            return status == "current"

        def public(item):
            # Navigation links have separate provenance. Never reuse unverified
            # links or precomputed alternatives embedded in the snapshot.
            return {
                k: v
                for k, v in item.items()
                if k not in ("checks", "decisions", "also_read")
            }

        def rank(items, reading):
            if axis:
                return []
            found = []
            # English terms and the original language of local notes both matter.
            han = set(re.findall(r"(?=([一-鿿]{2}))", query))
            for item in items:
                if not reading and (
                    item.get("audit") not in ("pass", "warn")
                    or not all(
                        isinstance(item.get(k), str) and item[k]
                        for k in ("verdict", "scope", "action", "summary", "title")
                    )
                ):
                    continue
                text = " ".join(
                    item.get(k, "")
                    for k in ("title", "summary", "scope", "external_id")
                )
                linked = item.get("paper") in focus
                overlap = sum(bool(p.search(text)) for p in patterns)
                zh = sum(s in text for s in han)
                # A single incidental word in an unrelated run must not carry a verdict.
                required = 1 if reading or len(patterns) < 2 else 2
                if not linked and (
                    paper
                    or (overlap + zh < required)
                    or (not reading and not overlap and len(han) > 3 and zh < 3)
                ):
                    continue
                found.append((3 * linked + overlap + min(zh, 6), item))
            unique = {}
            for _, item in sorted(found, key=lambda t: -t[0]):
                key = (
                    (
                        item.get("paper")
                        or item.get("external_id")
                        or normalized(item["title"])
                    )
                    if reading
                    else item["source"]
                )
                if len(unique) >= limit and key not in unique:
                    continue
                if not current(item):
                    continue
                if key in unique:
                    prior = unique[key]
                    if prior["source"] != item["source"] and reading:
                        prior.setdefault("also_read", []).append(
                            {k: item[k] for k in ("source", "sha256", "summary")}
                        )
                    continue
                if len(unique) < limit:
                    unique[key] = public(item)
            return list(unique.values())

        checked = {}

        def usable(obs):
            if not current(obs):
                return False
            key = obs["paper"]
            book = catalog.get(key, {})
            if not book.get("pdf") or book["sha256"] != obs["pdf_sha256"]:
                excluded.add("PDF")
                return False
            if key not in checked:
                checked[key] = {}
                if verified(library, book, files):
                    checked[key] = dict(
                        db.execute(
                            "SELECT page,content FROM pages WHERE path=?",
                            (book["pdf"],),
                        )
                    )
            quote = " ".join(obs["anchor"].split())
            if quote and quote in " ".join(checked[key].get(obs["page"], "").split()):
                return True
            excluded.add("page anchor")
            return False

        # Pointers curated outside the retrieval task never affect ranking or its evaluation.
        pinned = []
        requested = {row["arxiv"] for row in report["papers"] if "evidence" in row}
        for item in data.get("anchors", []):
            if item["paper"] in requested and usable(item):
                pinned.append(public(item))

        # Verify sources only for pertinent comparisons, including the other side.
        comparisons = []
        for pair in differences(data.get("observations", []), focus, axis, None):
            if all(usable(pair[k]) for k in ("left", "right")):
                comparisons.append(
                    dict(pair, left=public(pair["left"]), right=public(pair["right"]))
                )
                if len(comparisons) >= limit:
                    break
        result = dict(
            readings=rank(data.get("readings", []), True),
            lessons=rank(data.get("lessons", []), False),
            comparisons=comparisons,
            checked_pages=pinned,
        )
        if read(root) != board:
            raise ValueError("Team records changed during paper search")
        report["memory"] = result
        if excluded:
            report["warnings"].append(
                "Stale shared sources omitted · refresh the reading snapshot"
            )
    except (KeyError, TypeError, AttributeError, OSError, ValueError, RecursionError):
        report["warnings"].append(
            "Local memory unavailable · check the reading snapshot"
        )


def display(data):
    from forge_papers import safe

    for kind in ("readings", "lessons"):
        for item in data[kind]:
            status = (
                "reading lead"
                if kind == "readings"
                else " / ".join(
                    item[k] for k in ("audit", "scope", "verdict", "action")
                )
            )
            print(safe(f"  {status} · {item['title']} · {item['source']}"))
            print("    " + safe(item["summary"]))
            if item.get("limitation"):
                print("    Scope · " + safe(item["limitation"]))
            for alt in item.get("also_read", []):
                print(safe(f"    Related reading · {alt['source']} · {alt['summary']}"))
    for ref in data["checked_pages"]:
        print(
            safe(
                f"  Curated reference · {ref['paper']} p.{ref['page']} · {ref['anchor']}"
            )
        )
    for pair in data["comparisons"]:
        print(
            safe(
                f"  Check settings · {pair['axis']} / {pair['metric']} · {pair['relation']}"
            )
        )
        for side in ("left", "right"):
            r = pair[side]
            print(
                safe(
                    f"    {r['paper']} p.{r['page']} · {r['setting']} · {r['finding']}"
                )
            )


def main():
    import argparse
    from forge_papers import read_catalog

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--wiki",
        action="append",
        default=[],
        help="Approved paper directory relative to the library parent",
    )
    parser.add_argument(
        "--reviewed", type=Path, help="Local reviewed lessons and observations JSON"
    )
    args = parser.parse_args()
    library = args.library.resolve()
    notes = readings(library.parent, read_catalog(library), args.wiki)
    extra = json.loads(args.reviewed.read_bytes()) if args.reviewed else {}
    print(json.dumps(save(args.output, notes, **extra)))


if __name__ == "__main__":
    main()
