"""Import the public 2021Q3 AMLB results for an offline method-selection replay."""

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path

DIGEST = "3d48f5b8ffa836c34fd9741d970ab64704f945bdbe957b053577a1bd9ff4725c"

# Conservative grouping of related task names. Grouping does not establish independence.
FAMILIES = {
    "Airlines_DepDelay_10M": "airlines",
    "KDDCup09-Upselling": "KDDCup09_appetency",
    "QSAR-TID-10980": "QSAR-TID-11",
    "wine-quality-white": "wine_quality",
    "pc4": "kc1",
}


def convert(raw):
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Expected the pinned amlb_2021Q3.csv. See docs/replay.md")
    table = {}
    methods = set()
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        name = row["framework"]
        if row["constraint"] != "1h8c_gp3" or name in {
            "constantpredictor",
            "autosklearn2",
        }:
            continue
        methods.add(name)
        task = row["task"]
        key = (task, int(row["fold"]))
        result = table.setdefault(
            key,
            dict(
                family=FAMILIES.get(task, task),
                task=task,
                context=row["type"],
                scores={},
            ),
        )
        if name in result["scores"]:
            raise ValueError("Duplicate fold")
        # AMLB's result already negates log loss and RMSE.
        result["scores"][name] = float(row["result"]) if row["result"] else None
    # Charge the one absent fold the same failure penalty as an empty result.
    for item in table.values():
        for method in sorted(methods):
            item["scores"].setdefault(method, None)
    return [table[key] for key in sorted(table)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    print(json.dumps(convert(parser.parse_args().csv.read_bytes()), sort_keys=True))
