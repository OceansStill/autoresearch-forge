"""Tiny supervised fixture for the Forge training interface. Standard library only."""

import json
import math
from pathlib import Path
import random
import sys


def examples(seed, count):
    rng = random.Random(seed)
    for _ in range(count):
        x = rng.uniform(-1, 1)
        yield x, 0.5 * x + 0.8 * (x * x - 1 / 3) + rng.gauss(0, 0.01)


def train(request):
    item = json.loads(request.read_text(encoding="utf-8"))
    variant = item["variant"]
    rng = random.Random(item["seed"])
    weights = [rng.uniform(-0.1, 0.1) for _ in range(3)]
    velocity = [0.0] * 3
    validation = list(examples("validation-v1", 64))

    def features(x):
        # Vary only the third feature in the architecture study.
        if item["kind"] == "architecture":
            return [1, x, {"baseline": x, "control": x**3, "candidate": x**2}[variant]]
        return [1, x, x**2]

    def predict(x):
        return sum(w * v for w, v in zip(weights, features(x)))

    stream = examples(f"train-{item['seed']}", max(item["horizons"]))
    with request.with_name("metrics.jsonl").open("x", encoding="utf-8") as out:
        for step, (x, y) in enumerate(stream, 1):
            residual = predict(x) - y
            gradient = [residual * v for v in features(x)]
            velocity = [0.75 * v + g for v, g in zip(velocity, gradient)]
            delta = gradient
            if item["kind"] == "optimizer":
                if variant == "candidate":
                    delta = velocity
                elif variant == "control":
                    # Preserve the current gradient direction with the momentum norm.
                    scale = math.hypot(*velocity) / max(math.hypot(*gradient), 1e-12)
                    delta = [scale * g for g in gradient]
            lr = item["tuning"]["lr"]
            weights = [w - lr * d for w, d in zip(weights, delta)]
            if step in item["horizons"]:
                mse = sum((predict(x) - y) ** 2 for x, y in validation) / len(
                    validation
                )
                record = {
                    "step": step,
                    "split": item["validation_split"],
                    "value": mse,
                    "exposure": step,
                    "compute": step * len(weights),
                    "order": f"synthetic-v1-{item['seed']}-{step}",
                    "update_norm": lr * math.hypot(*delta),
                }
                print(json.dumps(record), file=out, flush=True)


if __name__ == "__main__":
    train(Path(sys.argv[1]))
