"""Versioned sample keys for the team board. Adapters supply exact dataset rules."""

from hashlib import sha256
import json


def digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


class SampleKeys:
    """Keep unversioned keys stable, including both old spellings of a fixed split."""

    def __init__(self, rules=None, *, legacy=False):
        self.rules = rules or {}
        self.applied = {}
        self.legacy = legacy
        self.aliases = {}
        self.old_keys = {}

    def key(self, dataset, split, sample, revision):
        if self.legacy:
            return digest([dataset, split, sample])
        if revision is not None:
            if not isinstance(revision, str) or not revision.strip():
                raise ValueError("Expected a nonempty dataset revision string")
            revision = revision.strip()
        splits = {split}
        versions = {revision}
        if dataset in self.rules:
            fixed_split, pinned = self.rules[dataset]
            self.applied[dataset] = self.rules[dataset]
            splits = {"", fixed_split}
            if split not in splits:
                raise ValueError("Sample split conflicts with a fixed dataset split")
            split = ""
            if revision == pinned or revision is None:
                versions = {None, pinned}
                revision = None

        def make(s, v):
            return digest([dataset, s, sample] + ([v] if v else []))

        key = make(split, revision)
        # Compare alternate forms only across different rule sets. Within one
        # ruleset an explicit, non-default revision always stays distinct.
        aliases = {make(s, v) for s in splits for v in versions} - {key}
        if aliases:
            self.aliases[key] = sorted(aliases)
        # 3.12 did not hash revisions. Keep possible matches for historical
        # exposure checks even when the original input has disappeared.
        if revision:
            self.old_keys[key] = {make(s, None) for s in splits}
        return key

    def metadata(self, used):
        return {
            "sample_schema": 2,
            "sample_rules_sha256": digest(self.applied),
            "sample_aliases": {k: v for k, v in self.aliases.items() if k in used},
            "_legacy_keys": self.old_keys,
        }


def overlap(candidate, prior, current, previous):
    """Return pairs so neither side can lose a blind role on a legacy collision."""
    pairs = {(k, k) for k in current.keys() & previous.keys()}
    if candidate.get("sample_rules_sha256") != prior.get("sample_rules_sha256"):
        for k, aliases in candidate.get("sample_aliases", {}).items():
            if k in current:
                pairs.update((k, old) for old in aliases if old in previous)
        for k, aliases in prior.get("sample_aliases", {}).items():
            if k in previous:
                pairs.update((new, k) for new in aliases if new in current)
    if "sample_schema" not in prior:
        for k, aliases in candidate.get("_legacy_keys", {}).items():
            if k in current:
                pairs.update((k, old) for old in aliases if old in previous)
    return pairs


def fingerprint(record, groups, rename=None):
    rename = rename or {}
    samples = {
        setting: digest(sorted(rename.get(k, k) for k in keys))
        for setting, keys in groups.items()
    }
    return digest(
        [
            record["model_sha256"],
            record["code_sha256"],
            record["settings_sha256"],
            samples,
        ]
    )


def same_experiment(candidate, prior, pairs):
    if candidate["fingerprint"] == prior["fingerprint"]:
        return True
    if (
        len(pairs) != len(candidate["samples"])
        or len(pairs) != len(prior["samples"])
        or all(a == b for a, b in pairs)
        or (
            "sample_schema" not in prior
            and any(b in candidate.get("_legacy_keys", {}).get(a, ()) for a, b in pairs)
        )
    ):
        return False
    mapping = dict(pairs)
    if (
        set(mapping) != candidate["samples"].keys()
        or set(mapping.values()) != prior["samples"].keys()
    ):
        return False
    # Compare the original per-arm grouping after renaming. Never rewrite
    # historical fingerprints or infer group equivalence from totals.
    return fingerprint(candidate, candidate["_groups"], mapping) == prior["fingerprint"]
