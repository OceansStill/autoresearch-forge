"""Exercise a trusted byte-LM candidate on small synthetic CPU tensors, without data or training."""

import argparse
import json
from pathlib import Path
import sys

from causal_lm import load_implementation


def probe(project):
    import torch

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from forge_training import check, require_current

    folder = project / "training"
    if folder.is_symlink() or (folder / "study.json").is_symlink():
        raise ValueError("Expected a local study")
    study = json.loads((folder / "study.json").read_text(encoding="utf-8"))
    check(study)
    require_current(project, study)
    key = study.get("implementation_sha256")
    if not key:
        raise ValueError("Configure a custom byte-LM study with --implementation first")
    hooks = load_implementation(folder / "candidate.py", key)
    torch.manual_seed(0)
    torch.set_num_threads(1)
    # Opposing signs and unequal magnitudes distinguish a gate from an addition.
    a = torch.tensor([[-2.0, -0.5, 0.25, 1.5]], requires_grad=True)
    b = torch.tensor([[0.2, 1.5, -1.0, 3.0]], requires_grad=True)
    if study["kind"] == "architecture":
        shape = (1, 3, 2 * study["tuning"][0]["width"])
        a, b = [torch.randn(shape, requires_grad=True) for _ in range(2)]
        reference = torch.nn.functional.silu(a) + b
        rng = torch.random.get_rng_state()
        actual = hooks["combine"](a, b)
        if actual.shape != reference.shape:
            raise ValueError("combine must preserve shape")
        grads = torch.autograd.grad(actual.sum(), (a, b), allow_unused=True)
        if not all(g is None or torch.isfinite(g).all() for g in grads):
            raise ValueError("Non-finite gradient")
        changed_a, changed_b = a.detach().clone(), b.detach().clone()
        changed_a[:, -1] += 1
        changed_b[:, -1] -= 2
        torch.random.set_rng_state(rng)
        alternative = hooks["combine"](changed_a, changed_b)
        detail = {
            "gradient_paths": [g is not None for g in grads],
            "earlier_outputs_changed": not torch.allclose(
                actual[:, :-1], alternative[:, :-1]
            ),
        }
    else:
        lr = study["tuning"][0]["lr"]
        # Resolve small steps against a nonzero parameter without float32 cancellation.
        p = torch.nn.Parameter(a.detach().double())
        optimizer = hooks["make_optimizer"]([p], lr)
        updates, controls = [], []
        # The second direction tests stateful rules as well as first-step behavior.
        for gradient in (b.detach().double(), a.detach().double()):
            before = p.detach().clone()
            optimizer.zero_grad(set_to_none=True)
            p.grad = gradient.clone()
            optimizer.step()
            delta = p.detach() - before
            updates.append(delta)
            controls.append(-gradient * (delta.norm() / gradient.norm()))
        optimizer.state_dict()
        actual, reference = torch.stack(updates), torch.stack(controls)
        detail = {"update_norms": [x.norm().item() for x in updates]}
    if not torch.isfinite(actual).all():
        raise ValueError("Non-finite operation")
    return dict(
        synthetic=True,
        implementation_sha256=key,
        candidate=study.get("track"),
        control=study["variants"]["control"],
        differs_on_probe=not torch.allclose(actual, reference),
        max_abs_difference=(actual - reference).abs().max().item(),
        **detail,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    try:
        print(json.dumps(probe(parser.parse_args().project.resolve()), allow_nan=False))
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
