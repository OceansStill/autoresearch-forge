"""Heuristics for PDF text layers with collapsed line breaks."""

from os.path import commonprefix
import re

# In-text pointers like "see Appendix A.1. We ..." are not headings.
APPENDIX = re.compile(
    r"(?:^|(?<=[.!?])\s+)(?:APPENDIX|Appendix|Supplementary Material)"
    r"(?:\s+[A-Z])?(?=\s+(?!Table\b|Figure\b)[A-Z][A-Za-z]{2,}|$)"
    r"|\b(?:APPENDIX|Appendix)\s+[A-Z]\s*[:—–-]\s*[A-Z]"
    r"|\b[A-Z]\.\d+(?:\.\d+)*\s+[A-Z][A-Z]{2,}\b"
)
AFTER_REFERENCES = re.compile(
    r"(?:^|\bPreprint\s+)A\.?\s+[A-Z][A-Za-z]{2,}(?=\s|$)"
    r"|(?<=[.!?])\s+A\s+[A-Z][A-Za-z]{2,}\s+[A-Z][A-Za-z]+"
    r"|\bA(?:\.1\.?|\.)?\s+(?:Additional|Experimental|Implementation|Proofs?|Training|Details|Limitations|Configuration|Derivations)\b"
    r"|\b(?:APPENDICES|Appendices|Supplementary Material|Appendix Overview)\b"
    r"|\b(?:Table|Figure)\s+[A-Z]?\d+\s*[:|]\s+[A-Z]"
)
CONTENTS = re.compile(r"\b(?:Appendix|Table of) Contents\b|(?:\.\s){8,}\d{1,3}\b", re.I)
REFERENCES = re.compile(
    r"\b(?:REFERENCES|References|BIBLIOGRAPHY|Bibliography)(?:\s+(?=[A-Z\[\d])|$)"
)
CUES = {
    "formula": re.compile(
        r"(?<!\w)[^\s=]{1,18}\s*(?:=|≔|:=|≈|∝|←|≜)\s*(?!\d+\s+[A-Z][a-z])[^\s=][^.;]{0,95}?\(\d+[a-z]?\)"
        r"|[a-zA-Zα-ωΑ-Ω][\w⊤′]*\s*(?:=|≔|:=|≈|∝|←|≜)\s*(?:[a-zA-Zα-ωΑ-Ω∑∏∥∇][^(\s]*\s*[(\[+−×]|[∑∏∥∇])"
    ),
    "experiment": re.compile(
        r"\b(?:Table|Figure|Fig\.)\s*[A-Z]?\d+(?:\.\d+)?\s*[:.|—–-]"
        r"|\b(?:Experimental Setup|Experimental Results|Ablation Stud(?:y|ies))\b"
        r"|\b(?:we (?:evaluate|measure|compare|test|ablate)|our experiments show)\b"
        r"|\b(?-i:EXPERIMENTS|ABLATIONS?)\b",
        re.I,
    ),
    "limitations": re.compile(
        r"\b(?:limitations|threats to validity|caveats|we (?:cannot|do not claim|make no claim|leave .{1,60} to future work)"
        r"|does not (?:fully |necessarily )?(?:separate|establish|isolate|imply|rule out|generalize|demonstrate)"
        r"|only (?:tested|evaluated)|limited to|single (?:random |training )?seed|remains unclear)\b",
        re.I,
    ),
}
KINDS = (*CUES, "appendix")


def sections(rows):
    """Split mixed pages. Do not assign an appendix label to the preceding body."""
    references = appendix = False
    previous = ""
    for number, text in rows:
        # Strip running titles only to find a transition out of references.
        # All returned excerpts must remain literal substrings of the index.
        current = text
        if references:
            prefix = commonprefix([previous, text]).rpartition(" ")[0]
            if len(prefix) >= 12:
                text = text[len(prefix) :].lstrip()
        previous = current
        heading = REFERENCES.search(text)
        if heading:
            if heading.start() and not references:
                yield number, text[: heading.start()], appendix
            text = text[heading.end() :]
            references, appendix = True, False
        if not appendix:
            start = APPENDIX.search(text)
            if references:
                after = AFTER_REFERENCES.search(text)
                if after and (not start or after.start() < start.start()):
                    start = after
            if start:
                if start.start() and not references:
                    yield number, text[: start.start()], False
                text = text[start.start() :]
                references, appendix = False, True
        if text and not references and not CONTENTS.search(text):
            yield number, text, appendix


def excerpt(text, center):
    left, right = max(0, center - 76), min(len(text), center + 148)
    if left and (space := text.find(" ", left, center)) >= 0:
        left = space + 1
    if right < len(text) and (space := text.rfind(" ", center, right)) > center:
        right = space
    return text[left:right].strip()


def anchors(text, appendix, patterns):
    """Prioritize short verbatim passages with multiple distinct query concepts."""
    hits = [list(pattern.finditer(text)) for pattern in patterns]
    matched = [group[0].group() for group in hits if group]
    if patterns and not matched:
        return {}
    positions = [m.start() for group in hits for m in group]
    cues = {
        kind: [m.start() for m in regex.finditer(text)] for kind, regex in CUES.items()
    }
    if appendix:
        cues["appendix"] = positions or [0]
    cues["text"] = positions or [0]

    def proximity(pos):
        return sum(
            max((1 / (1 + abs(m.start() - pos) / 100) for m in group), default=0)
            for group in hits
        )

    result = {}
    for kind, locations in cues.items():
        if not locations:
            continue

        def strength(pos):
            bonus = 0
            if kind == "formula" and re.search(r"\(\d+[a-z]?\)", text[pos : pos + 110]):
                bonus = 0.3
            elif kind == "limitations" and text[pos:].startswith(
                ("Limitations", "LIMITATIONS")
            ):
                bonus = 0.3
            elif kind == "experiment" and text[pos:].startswith(("Figure", "Table")):
                bonus = 0.2
            return proximity(pos) + bonus

        center = max(locations, key=strength)
        span = excerpt(text, center)
        nearby = [m.group() for p in patterns if (m := p.search(span))]
        result[kind] = (strength(center), span, matched, nearby)
    return result


# These are extraction cues, never assignments of treatment or control.
CONTROL = re.compile(
    r"\b(?:compared (?:to|with)|baseline(?:s)?|control (?:group|condition|model)|"
    r"matched (?:compute|budget|parameters)|holding .*? fixed|ablation(?:s)?|"
    r"with and without|versus|vs\.)\b",
    re.I,
)
LABEL = re.compile(r"\b(?:Table|Figure|Fig\.|Eq\.)\s*[A-Z]?\d+(?:\.\d+)?\b", re.I)
METRIC = re.compile(
    r"\b(?:accuracy|perplexity|PPL|NLL|loss|AUC|precision|recall|F1|"
    r"throughput|latency|confidence interval|standard deviation)\b",
    re.I,
)
DETAIL = re.compile(
    r"\b\d[\d,.]*\s*(?:%|[KMGBT]?(?:\s*(?:tokens|parameters))|"
    r"seeds?|steps?|layers?|epochs?|runs?|iterations?|loops?)(?!\w)",
    re.I,
)


def extract(rows, patterns, preferred=()):
    """Select one source span per role. Coordinates refer to the indexed PDF page."""
    full = dict(rows)
    best = {}
    for page, text, appendix in sections(rows):
        base = full[page].index(text)
        for kind, cue in {**CUES, "control": CONTROL}.items():
            for hit in cue.finditer(text):
                left = max(0, hit.start() - 135)
                right = min(len(text), hit.end() + 235)
                span = text[left:right]
                labels = list(dict.fromkeys(LABEL.findall(span)))
                metrics = list(dict.fromkeys(METRIC.findall(span)))
                details = list(dict.fromkeys(DETAIL.findall(span)))
                strength = (
                    sum(bool(p.search(span)) for p in patterns),
                    page in preferred,
                    int(
                        kind == "formula"
                        and bool(re.search(r"\(\d+[a-z]?\)", hit.group()))
                    )
                    + int(kind in ("experiment", "control") and bool(metrics))
                    + int(kind in ("experiment", "control") and bool(details)),
                )
                if kind in best and strength <= best[kind][0]:
                    continue
                best[kind] = (
                    strength,
                    dict(
                        page=page,
                        start=base + left,
                        stop=base + right,
                        anchor=span,
                        cue=hit.group(),
                        appendix=appendix,
                        labels=labels,
                        metrics=metrics,
                        conditions=details,
                        matched_groups=strength[0],
                        status="candidate",
                    ),
                )
    return {name: row for name, (_, row) in best.items()}
