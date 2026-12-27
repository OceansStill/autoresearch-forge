"""Configure a local byte-level Transformer or run one frozen Forge trial."""

import argparse
import ast
from hashlib import sha256
import json
import math
from pathlib import Path
import sys


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_signature(source, entry, filename):
    """Catch obvious interface errors at setup without importing candidate code."""
    tree = ast.parse(source, filename=filename)
    compile(tree, filename, "exec")
    definitions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry
    ]
    if not definitions or not isinstance(definitions[-1], ast.FunctionDef):
        raise ValueError(f"Define {entry} in the selected implementation")
    args = definitions[-1].args
    positional = len(args.posonlyargs) + len(args.args)
    if (
        positional - len(args.defaults) > 2
        or (positional < 2 and args.vararg is None)
        or None in args.kw_defaults
    ):
        raise ValueError(f"{entry} must accept two positional arguments")


def configure():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from forge_training import add_window_argument, check_window, project_context

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    for name in ("train", "validation", "holdout"):
        parser.add_argument(
            "--" + name, type=Path, required=True, help="Path relative to the project"
        )
    parser.add_argument("--kind", choices=["architecture", "optimizer"])
    parser.add_argument(
        "--candidate", help="Bind the configured study to this candidate card"
    )
    parser.add_argument(
        "--implementation",
        type=Path,
        help="Trusted project-relative Python file defining combine(a, b) or make_optimizer(params, lr)",
    )
    parser.add_argument(
        "--synthetic", action="store_true", help="Label synthetic test data"
    )
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--length", type=int, default=128)
    parser.add_argument("--width", type=int, default=128)
    parser.add_argument("--layers", type=int, default=2)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 19])
    parser.add_argument("--horizons", type=int, nargs="+", default=[100, 500, 1000])
    parser.add_argument("--lr", type=float, nargs="+", default=[0.0003, 0.001])
    add_window_argument(parser)
    args = parser.parse_args()
    try:
        check_window(args.learning_window)
    except ValueError as error:
        parser.error(str(error))
    project = args.project.expanduser().resolve()
    folder = project / "training"
    plan = json.loads((project / "forge-plan.json").read_text())
    kind = args.kind or plan["workflow"]
    if kind not in ("architecture", "optimizer"):
        parser.error("Select --kind architecture or optimizer")
    if folder.exists() or folder.is_symlink():
        parser.error("Preserving an existing training directory. Choose a new project.")
    if min(args.length, args.width, args.layers, args.batch) < 1 or args.width % 4:
        parser.error("Choose positive dimensions and a width divisible by four")
    if (
        args.horizons != sorted(set(args.horizons))
        or min(args.horizons) < 1
        or min(args.seeds) < 0
    ):
        parser.error("Use positive increasing horizons and nonnegative seeds")
    if (
        len(set(args.seeds)) != len(args.seeds)
        or len(set(args.lr)) != len(args.lr)
        or any(x <= 0 or not math.isfinite(x) for x in args.lr)
    ):
        parser.error("Use distinct seeds and distinct positive learning rates")
    files = {}
    for name in ("train", "validation", "holdout"):
        src = (project / getattr(args, name)).resolve()
        if (
            not src.is_relative_to(project)
            or not src.is_file()
            or src.stat().st_size <= args.length
        ):
            parser.error(f"Expected a local {name} file longer than one context")
        if any(src.samefile(path) for path in files.values()):
            parser.error("Use disjoint splits")
        files[name] = src
    hashes = {name: digest(files[name]) for name in ("train", "validation")}
    if hashes["train"] == hashes["validation"]:
        parser.error("Train and validation data are identical")
    shape = {
        k: getattr(args, k) for k in ("width", "layers", "batch", "length", "device")
    }
    names = (
        ["additive GELU", "additive SiLU", "multiplicative SiLU"]
        if kind == "architecture"
        else ["SGD", "SGD scaled to local Adam update norm", "Adam"]
    )
    study = {
        "project_context": project_context(project),
        "kind": kind,
        "synthetic": args.synthetic,
        "source_revision": "forge-byte-lm-v1",
        "variants": dict(zip(("baseline", "control", "candidate"), names)),
        "splits": {k: str(v.relative_to(project)) for k, v in files.items()},
        "metric": "validation_nll_per_byte",
        "direction": "min",
        "seeds": args.seeds,
        "horizons": args.horizons,
        "learning_window": args.learning_window,
        "tuning": [dict(shape, lr=lr, data_hashes=hashes) for lr in args.lr],
        "exposure_unit": "bytes",
        "compute_unit": "forward linear-layer MACs during training",
        "compute_tolerance": 0,
    }
    if args.candidate is not None:
        from forge_evidence import candidate_record

        try:
            study.update(
                track=args.candidate,
                candidate_record=candidate_record(project, args.candidate),
            )
        except ValueError as error:
            parser.error(str(error))
    if args.implementation is not None:
        path = (project / args.implementation).resolve()
        if (
            args.implementation.is_absolute()
            or not path.is_relative_to(project)
            or not path.is_file()
        ):
            parser.error("Choose a project-relative implementation file")
        if any(path.samefile(split) for split in files.values()):
            parser.error("Keep the implementation separate from every data split")
        source = path.read_bytes()
        entry = "combine" if kind == "architecture" else "make_optimizer"
        try:
            check_signature(source, entry, path.name)
        except (SyntaxError, ValueError) as error:
            parser.error(str(error))
        fingerprint = sha256(source).hexdigest()
        study["implementation_sha256"] = fingerprint
        study["source_revision"] = f"forge-byte-lm-v2:{fingerprint}"
        study["variants"]["candidate"] = f"{entry} · {fingerprint[:12]}"
        if kind == "optimizer":
            study["variants"]["control"] = "SGD scaled to local candidate update norm"
    elif args.candidate:
        print(
            f"Built-in example only · {names[2]}. A card identifies a hypothesis. Use --implementation for custom code."
        )
    folder.mkdir()
    if args.implementation is not None:
        (folder / "candidate.py").write_bytes(source)
    (folder / "trainer.py").write_bytes(Path(__file__).read_bytes())
    (folder / "study.json").write_text(json.dumps(study, indent=2) + "\n")
    print(f"Prepared {kind} · inspect training/study.json before training")


def load_implementation(path, expected):
    """Execute only the reviewed bytes, on an explicit probe or training run."""
    if path.is_symlink() or sha256(source := path.read_bytes()).hexdigest() != expected:
        raise ValueError("Candidate implementation changed")
    namespace = {"__name__": "forge_candidate", "__file__": str(path)}
    exec(compile(source, str(path), "exec"), namespace)
    return namespace


def checked_combine(combine, a, b):
    import torch

    output = combine(a, b)
    if (
        not isinstance(output, torch.Tensor)
        or output.shape != a.shape
        or output.device != a.device
        or output.dtype != a.dtype
    ):
        raise ValueError("combine must preserve shape, device and dtype")
    return output


def checked_optimizer(factory, params, lr):
    opt = factory(params, lr)
    for name in ("zero_grad", "step", "state_dict"):
        if not callable(getattr(opt, name, None)):
            raise ValueError(
                f"make_optimizer must return an optimizer supporting {name}()"
            )
    return opt


def train(request):
    import torch
    from torch import nn
    from torch.nn import functional as F

    job = json.loads(request.read_text())
    opts = job["tuning"]
    device = opts["device"]
    torch.manual_seed(job["seed"])
    if device == "cpu":
        torch.set_num_threads(1)
    batch, length, width, depth = (
        opts[k] for k in ("batch", "length", "width", "layers")
    )
    branch = job["variant"] if job["kind"] == "architecture" else "baseline"
    custom = job.get("implementation_sha256")

    def load(name):
        path = Path(job[name + "_split"]).resolve()
        if (
            not path.is_relative_to(Path.cwd())
            or digest(path) != opts["data_hashes"][name]
        ):
            raise ValueError("Data changed. Create a new study.")
        return torch.from_file(str(path), size=path.stat().st_size, dtype=torch.uint8)

    training, validation = load("train"), load("validation")

    class Block(nn.Module):
        def __init__(self):
            super().__init__()
            self.attn = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 3 * width))
            self.out = nn.Linear(width, width)
            self.ff = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 4 * width))
            self.down = nn.Linear(2 * width, width)

        def forward(self, x):
            b, t, _ = x.shape
            q, k, v = (
                self.attn(x).reshape(b, t, 3, 4, width // 4).permute(2, 0, 3, 1, 4)
            )
            h = F.scaled_dot_product_attention(q, k, v, is_causal=True)
            x = x + self.out(h.transpose(1, 2).reshape(b, t, width))
            a, b = self.ff(x).chunk(2, dim=-1)
            if custom and branch == "candidate":
                return x + self.down(checked_combine(method["combine"], a, b))
            signal = F.gelu(a) if branch == "baseline" else F.silu(a)
            return x + self.down(signal * b if branch == "candidate" else signal + b)

    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(256, width)
            self.pos = nn.Parameter(torch.zeros(length, width))
            self.layers = nn.Sequential(
                *(Block() for _ in range(depth)),
                nn.LayerNorm(width),
                nn.Linear(width, 256),
            )

        def forward(self, tokens):
            return self.layers(self.emb(tokens) + self.pos)

    model = Model().to(device)
    method = {}
    if custom and (
        branch == "candidate"
        or (job["kind"] == "optimizer" and job["variant"] != "baseline")
    ):
        method = load_implementation(Path(__file__).with_name("candidate.py"), custom)
    params = list(model.parameters())
    lr = opts["lr"]
    if custom and job["kind"] == "optimizer" and job["variant"] != "baseline":
        opt = checked_optimizer(method["make_optimizer"], params, lr)
    else:
        opt = torch.optim.Adam(params, lr=lr)
    use_sgd = job["kind"] == "optimizer" and job["variant"] != "candidate"
    sampler = torch.Generator().manual_seed(job["seed"])
    macs = sum(
        layer.in_features * layer.out_features
        for layer in model.modules()
        if isinstance(layer, nn.Linear)
    )
    stream = sha256()
    validation_windows = validation.unfold(0, length + 1, length)

    def loss(rows):
        data = rows.to(device=device, dtype=torch.long)
        return F.cross_entropy(
            model(data[:, :-1]).flatten(0, 1), data[:, 1:].reshape(-1)
        )

    @torch.no_grad()
    def evaluate():
        model.eval()
        score = sum(loss(x).item() * len(x) for x in validation_windows.split(batch))
        model.train()
        return score / len(validation_windows)

    def norm(vectors):
        return torch.stack([v.square().sum() for v in vectors]).sum().sqrt()

    with request.with_name("metrics.jsonl").open("x") as out:
        for step in range(1, max(job["horizons"]) + 1):
            starts = torch.randint(len(training) - length, (batch,), generator=sampler)
            stream.update(starts.numpy().tobytes())
            rows = training[starts[:, None] + torch.arange(length + 1)]
            opt.zero_grad(set_to_none=True)
            loss(rows).backward()
            with torch.no_grad():
                before = [p.clone() for p in params]
                if use_sgd:
                    # An optimizer can overwrite or clear gradients during step().
                    gradients = [p.grad.clone() for p in params]
                opt.step()
                update = norm(p - old for p, old in zip(params, before))
                if use_sgd:
                    factor = lr
                    if job["variant"] == "control":
                        factor = update / norm(gradients).clamp_min(1e-12)
                    for p, old, gradient in zip(params, before, gradients):
                        p.copy_(old - factor * gradient)
                    update = norm(p - old for p, old in zip(params, before))
            if step in job["horizons"]:
                exposure = step * batch * length
                value = evaluate()
                record = dict(
                    step=step,
                    split=job["validation_split"],
                    metric=job["metric"],
                    value=value,
                    exposure=exposure,
                    compute=exposure * macs,
                    order=stream.hexdigest(),
                    update_norm=update.item(),
                    torch_version=str(torch.__version__),
                )
                torch.save(
                    {
                        "model": model.state_dict(),
                        "optimizer": opt.state_dict(),
                        "step": step,
                        "sampler_state": sampler.get_state(),
                        "study_id": job["study_id"],
                    },
                    request.with_name(f"checkpoint-{step}.pt"),
                )
                print(json.dumps(record, allow_nan=False), file=out, flush=True)


if __name__ == "__main__":
    if Path(__file__).name == "trainer.py":
        train(Path(sys.argv[1]))
    else:
        configure()
