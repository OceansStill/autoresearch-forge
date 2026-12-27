"""Exercise a trusted byte-LM candidate on small synthetic CPU tensors, without data or training."""

import argparse
import json
from pathlib import Path
import sys

if __package__:
    from .causal_lm import checked_combine, checked_optimizer, load_implementation
else:
    from causal_lm import checked_combine, checked_optimizer, load_implementation


def architecture_probe(combine, width):
    """Replace each input's future separately while replaying the same CPU RNG."""
    import torch

    checks = []
    # A translation of all channels can disappear under LayerNorm. Draw fresh,
    # independent channels and also test a cut away from the last position.
    generator = torch.Generator().manual_seed(1)
    for length in (3, 7):
        shape = (1, length, 2 * width)
        inputs = [torch.randn(shape, requires_grad=True) for _ in range(2)]
        rng = torch.random.get_rng_state()

        def forward(pair):
            torch.random.set_rng_state(rng)
            output = checked_combine(combine, *pair)
            if not torch.isfinite(output).all():
                raise ValueError("Non-finite operation")
            return output

        for grad_enabled in (True, False):
            with torch.set_grad_enabled(grad_enabled):
                original = forward(inputs)
                if not torch.allclose(original, forward(inputs)):
                    raise ValueError(
                        "combine changed on identical inputs with the same CPU RNG"
                    )
                if grad_enabled:
                    if not original.requires_grad:
                        raise ValueError("combine detached both inputs")
                    grads = torch.autograd.grad(
                        original.sum(), inputs, allow_unused=True
                    )
                    if not all(g is None or torch.isfinite(g).all() for g in grads):
                        raise ValueError("Non-finite gradient")
                    if length == 3:
                        actual = original.detach()
                        reference = (
                            torch.nn.functional.silu(inputs[0]).detach()
                            + inputs[1].detach()
                        )
                        paths = [g is not None for g in grads]
                for cut in (1, length // 2, length - 1) if length > 3 else (1, 2):
                    for index, name in enumerate(("a", "b")):
                        changed = list(inputs)
                        replacement = inputs[index].detach().clone()
                        replacement[:, cut:].normal_(generator=generator)
                        changed[index] = replacement.requires_grad_()
                        prefix = original.detach()[:, :cut]
                        alternative = forward(changed).detach()[:, :cut]
                        checks.append(
                            dict(
                                length=length,
                                prefix_length=cut,
                                input=name,
                                grad_enabled=grad_enabled,
                                changed=not torch.allclose(prefix, alternative),
                                max_abs_difference=(prefix - alternative)
                                .abs()
                                .max()
                                .item(),
                            )
                        )
    return (
        actual,
        reference,
        {
            "gradient_paths": paths,
            "earlier_outputs_changed": any(row["changed"] for row in checks),
            "prefix_checks": checks,
        },
    )


def optimizer_probe(factory, lr):
    import torch

    # Resolve small step sizes against a nonzero parameter in double precision.
    a = torch.tensor([[-2.0, -0.5, 0.25, 1.5]], dtype=torch.float64)
    b = torch.tensor([[0.2, 1.5, -1.0, 3.0]], dtype=torch.float64)
    p = torch.nn.Parameter(a.clone())
    optimizer = checked_optimizer(factory, [p], lr)
    updates, controls = [], []
    # The second direction tests stateful rules as well as first-step behavior.
    for gradient in (b, a):
        before = p.detach().clone()
        optimizer.zero_grad(set_to_none=True)
        if p.grad is not None and torch.count_nonzero(p.grad):
            raise ValueError("Optimizer left stale gradients after zero_grad")
        p.grad = gradient.clone()
        optimizer.step()
        delta = p.detach() - before
        if not torch.isfinite(delta).all():
            raise ValueError("Non-finite optimizer update")
        updates.append(delta)
        controls.append(-gradient * (delta.norm() / gradient.norm()))
    if not isinstance(optimizer.state_dict(), dict):
        raise ValueError("Optimizer state_dict() must return a dictionary")
    return (
        torch.stack(updates),
        torch.stack(controls),
        {"update_norms": [x.norm().item() for x in updates]},
    )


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
    torch.set_num_threads(1)
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(0)
        slot = study["tuning"][0]
        if study["kind"] == "architecture":
            actual, reference, detail = architecture_probe(
                hooks["combine"], slot["width"]
            )
        else:
            actual, reference, detail = optimizer_probe(
                hooks["make_optimizer"], slot["lr"]
            )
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
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit nonzero on observed future dependence",
    )
    args = parser.parse_args()
    try:
        result = probe(args.project.resolve())
        print(json.dumps(result, allow_nan=False))
        if args.strict and result.get("earlier_outputs_changed"):
            parser.exit(
                1, "Future inputs changed earlier outputs. Inspect prefix_checks.\n"
            )
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as error:
        parser.error(str(error))
