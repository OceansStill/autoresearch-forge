"""Optional offline multilingual page retrieval. No downloads or model code imports."""

from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from forge_passages import sections

FORMAT = "forge-spans-v1"
WINDOW = 128


def fingerprint(files):
    return sha256(json.dumps(sorted(files.items())).encode()).hexdigest()


@lru_cache(maxsize=1)
def encoder(path, versions):
    import numpy as np
    from tokenizers import Tokenizer
    import onnxruntime as ort

    model = (path / "model.onnx").read_bytes()
    vocab = (path / "tokenizer.json").read_bytes()
    token = Tokenizer.from_str(vocab.decode())
    token.no_padding()
    token.enable_truncation(max_length=WINDOW, stride=16)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    names = {v.name for v in session.get_inputs()}
    if (
        not {"input_ids", "attention_mask"}
        <= names
        <= {"input_ids", "attention_mask", "token_type_ids"}
    ):
        raise ValueError("Expected a token embedding encoder")

    def embed(batch):
        shape = (len(batch), max(len(v) for v in batch))
        values = np.zeros(shape, dtype=np.int64)
        mask = np.zeros_like(values)
        for i, ids in enumerate(batch):
            values[i, : len(ids)] = ids
            mask[i, : len(ids)] = 1
        feed = {"input_ids": values, "attention_mask": mask}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.zeros_like(values)
        try:
            hidden = session.run(None, feed)[0]
        except Exception as exc:
            raise ValueError("Local encoder inference failed") from exc
        if hidden.ndim != 3 or hidden.shape[:2] != shape:
            raise ValueError("Expected per-token hidden states")
        # The denominator of mean pooling cancels under L2 normalization.
        pooled = (hidden * mask[:, :, None].astype("float32")).sum(axis=1)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or np.any(norms == 0):
            raise ValueError("Invalid embedding")
        return (pooled / norms).astype("<f4")

    return token, embed, sha256(model).hexdigest() + "/" + sha256(vocab).hexdigest()


def load(folder):
    folder = Path(folder).expanduser().resolve()
    try:
        return encoder(
            folder,
            tuple(
                (folder / f).stat().st_mtime_ns
                for f in ("model.onnx", "tokenizer.json")
            ),
        )
    except (ImportError, OSError):
        raise
    except Exception as exc:
        # Tokenizers and ONNX Runtime report different native exception classes.
        raise ValueError("Cannot load local tokenizer or encoder") from exc


def windows(token, pages):
    original = dict(pages)
    for number, text, _ in sections(pages):
        offset = original[number].index(text)
        first = token.encode(text)
        for piece in [first, *first.overflowing]:
            spans = [(a, b) for a, b in piece.offsets if b > a]
            if spans:
                yield number, offset + spans[0][0], offset + spans[-1][1], piece.ids


def build(root, folder, target):
    """Replace only a recognized index, after all embeddings have been written."""
    import sqlite3
    from forge_papers import read_catalog, verified

    target = Path(target).expanduser().absolute()
    if target.is_symlink():
        raise ValueError("Use a separate vector index file")
    if target.exists():
        with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as old:
            try:
                if old.execute("SELECT format FROM manifest").fetchone() != (FORMAT,):
                    raise ValueError("Unrecognized vector index")
            except sqlite3.Error as exc:
                raise ValueError(
                    "Use a new path or an existing Forge vector index"
                ) from exc
    root = Path(root).expanduser().resolve()
    books = read_catalog(root)
    token, embed, model = load(folder)
    with (
        closing(
            sqlite3.connect((root / "pages.sqlite").as_uri() + "?mode=ro", uri=True)
        ) as db,
        tempfile.TemporaryDirectory(dir=target.parent) as tmp,
    ):
        db.execute("BEGIN")
        files = {k: (h, n) for k, h, n in db.execute("SELECT path,sha256,n FROM files")}
        docs = {b["pdf"]: b for b in books.values() if b.get("pdf")}
        if not files or set(docs) != set(files):
            raise ValueError("Update the library page index before embedding")
        path = Path(tmp) / "vectors"
        with closing(sqlite3.connect(path)) as out, out:
            out.execute("CREATE TABLE manifest(format, model, files)")
            out.execute(
                "INSERT INTO manifest VALUES (?,?,?)",
                (FORMAT, model, fingerprint(files)),
            )
            out.execute("CREATE TABLE spans(path,page,start,stop,vector)")
            batch = []

            def flush():
                if batch:
                    vectors = embed([v[-1] for v in batch])
                    out.executemany(
                        "INSERT INTO spans VALUES(?,?,?,?,?)",
                        [(*v[:-1], e.tobytes()) for v, e in zip(batch, vectors)],
                    )
                    batch.clear()

            for name, book in sorted(docs.items()):
                if not verified(root, book, files):
                    raise ValueError("Stale or unsafe PDF " + name)
                pages = db.execute(
                    "SELECT page,content FROM pages WHERE path=? ORDER BY page", (name,)
                ).fetchall()
                if [p for p, _ in pages] != list(range(1, book["pages"] + 1)):
                    raise ValueError("Incomplete pages " + name)
                for piece in windows(token, pages):
                    batch.append((name, *piece))
                    if len(batch) == 16:
                        flush()
            flush()
            count = out.execute("SELECT COUNT(*) FROM spans").fetchone()[0]
            if not count:
                raise ValueError("No searchable text")
        path.chmod(0o600)
        os.replace(path, target)
    return dict(papers=len(files), spans=count, encoder=model)


def nearest(query, folder, target, files, names, limit):
    """Return bounded passage coordinates. The caller checks the actual PDF before display."""
    import sqlite3
    import numpy as np

    path = Path(target).expanduser().resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        token, embed, model = load(folder)
        if db.execute("SELECT * FROM manifest").fetchone() != (
            FORMAT,
            model,
            fingerprint(files),
        ):
            raise ValueError("Stale index or encoder")
        vector = embed([token.encode(query).ids])[0]
        rows = [
            (k, p, i, j, v)
            for k, p, i, j, v in db.execute("SELECT * FROM spans")
            if k in names
        ]
    if not rows:
        return []
    if not all(len(r[-1]) == vector.nbytes for r in rows):
        raise ValueError("Wrong embedding dimensions")
    matrix = np.frombuffer(b"".join(r[-1] for r in rows), dtype="<f4").reshape(
        len(rows), -1
    )
    scores = np.einsum("ij,j->i", matrix, vector)
    if not np.isfinite(scores).all():
        raise ValueError("Invalid similarity")
    results = []
    seen = set()
    for i in np.argsort(-scores, kind="stable"):
        name, page, start, stop = rows[i][:4]
        if scores[i] < 0.35 or len(results) >= limit:
            break
        if name not in seen:
            results.append((name, page, start, stop, round(float(scores[i]), 6)))
            seen.add(name)
    return results
