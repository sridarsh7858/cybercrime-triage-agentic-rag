"""RAG fusion, step 1: does retrieving similar PAST complaints improve the fine-tuned classifier?

    complaint ──► fine-tuned HingRoBERTa ──► p_model (29 sub-types, 13 categories)
             └──► retrieve top-k similar TRAIN complaints ──► label vote p_rag
    final = alpha * p_model + (1 - alpha) * p_rag            (late fusion, no retraining)

Two retrievers are compared:
  hybrid  = the app's retriever (BM25 + nomic vectors, RRF) over the TRAIN index (data/i4c_cyberguard/index)
  ftemb   = cosine similarity of the fine-tuned model's own [CLS] vectors (task-tuned embedding space)
Vote weights: hybrid = RRF score of each hit; ftemb = exp(cosine / TAU).

Rules (same as every other experiment): the index holds TRAIN rows only (no leak; val/test groups never
appear in train); k, alpha (and TAU) are chosen on VAL; TEST is scored once per configuration.
Selection metric: sub-type macro-F1 for the sub-type rows; category rows are tuned on category macro-F1.

Run (from the repo root, GPU free, Ollama running for the nomic query vectors):
    uv run python scripts/eval_fusion.py --run models/hing-roberta
Caches (re-runs are seconds): <run>/fusion/*.npy|json.  Report: <run>/fusion/fusion_report.txt
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, f1_score
from transformers import AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from finetune import CAT, SUB, TEXT, TwoHeadClassifier, load_data  # noqa: E402

KS = [3, 5, 10, 20]
ALPHAS = [round(a, 1) for a in np.arange(0, 1.01, 0.1)]
TAUS = [0.02, 0.05, 0.1]
POOL = 20


# ---------------------------------------------------------------- model outputs
@torch.no_grad()
def model_outputs(model, tok, texts: list[str], device: str, bs: int = 32, max_len: int = 256):
    """Softmax probs of both heads + L2-normalised [CLS] vectors, in input order."""
    enc = tok(texts, truncation=True, max_length=max_len)["input_ids"]
    order = np.argsort([len(x) for x in enc])
    ps = np.zeros((len(texts), model.sub_head.out_features), dtype=np.float32)
    pc = np.zeros((len(texts), model.cat_head.out_features), dtype=np.float32)
    vec = np.zeros((len(texts), model.encoder.config.hidden_size), dtype=np.float32)
    pad = tok.pad_token_id
    for s in range(0, len(order), bs):
        idx = order[s:s + bs]
        L = max(len(enc[i]) for i in idx)
        ids = torch.full((len(idx), L), pad, dtype=torch.long)
        mask = torch.zeros((len(idx), L), dtype=torch.long)
        for j, i in enumerate(idx):
            ids[j, :len(enc[i])] = torch.tensor(enc[i])
            mask[j, :len(enc[i])] = 1
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
            h = model.encoder(input_ids=ids.to(device), attention_mask=mask.to(device)).last_hidden_state[:, 0]
            ls, lc = model.sub_head(h), model.cat_head(h)
        ps[idx] = torch.softmax(ls.float(), -1).cpu().numpy()
        pc[idx] = torch.softmax(lc.float(), -1).cpu().numpy()
        v = h.float()
        vec[idx] = (v / v.norm(dim=-1, keepdim=True)).cpu().numpy()
    return ps, pc, vec


# ---------------------------------------------------------------- retrieval
def hybrid_neighbours(texts: list[str], k: int = max(KS)) -> list[list[tuple[str, float]]]:
    """App retriever (BM25 + nomic, RRF), batched for speed. Returns [(doc_id, rrf_score)] best first."""
    from app.services.retrieve import HybridRetriever, query_prefix, rrf
    r = HybridRetriever()
    out = []
    t0 = time.time()
    for s in range(0, len(texts), 64):
        chunk = texts[s:s + 64]
        vecs = r.embed([query_prefix(t) for t in chunk])
        res = r.collection.query(query_embeddings=vecs, n_results=POOL, include=[])
        for t, ve in zip(chunk, res["ids"]):
            out.append(rrf([r.bm25_search(t, POOL), list(ve)])[:k])
        if s % 3200 == 0:
            print(f"  hybrid {s + len(chunk):,}/{len(texts):,}  {time.time() - t0:.0f}s", flush=True)
    return out


def bm25_neighbours(doc_texts: list[str], texts: list[str], k: int = max(KS)) -> list[list[tuple[int, float]]]:
    """BM25 over the given TRAIN texts (built in memory; used for datasets without the app index)."""
    import bm25s
    from app.services.retrieve import tokenize
    bm = bm25s.BM25()
    bm.index([tokenize(t) or ["empty"] for t in doc_texts], show_progress=False)
    vocab = bm.vocab_dict
    out = []
    for t in texts:
        q = [w for w in tokenize(t) if w in vocab]
        if not q:
            out.append([])
            continue
        idx, sc = bm.retrieve([q], k=k, show_progress=False)
        out.append([(int(i), float(s)) for i, s in zip(idx[0], sc[0])])
    return out


def ftemb_neighbours(q: np.ndarray, docs: np.ndarray, device: str, k: int = max(KS)):
    D = torch.tensor(docs, device=device, dtype=torch.float16)
    idx_all, sim_all = [], []
    for s in range(0, len(q), 1024):
        sim = torch.tensor(q[s:s + 1024], device=device, dtype=torch.float16) @ D.T
        v, i = sim.topk(k, dim=-1)
        idx_all.append(i.cpu().numpy())
        sim_all.append(v.float().cpu().numpy())
    return np.concatenate(idx_all), np.concatenate(sim_all)


# ---------------------------------------------------------------- fusion
def vote(nb_labels: np.ndarray, nb_w: np.ndarray, k: int, n: int) -> np.ndarray:
    """Weighted label vote of the top-k neighbours -> probability vector per row."""
    p = np.zeros((len(nb_labels), n), dtype=np.float32)
    rows = np.repeat(np.arange(len(nb_labels)), k)
    np.add.at(p, (rows, nb_labels[:, :k].ravel()), nb_w[:, :k].ravel())
    s = p.sum(1, keepdims=True)
    return np.divide(p, s, out=np.full_like(p, 1.0 / n), where=s > 0)


def metrics(y_sub, y_cat, p_sub_ix, p_cat_ix, subs, cats, sub2cat) -> dict:
    ps, pc = np.array(subs)[p_sub_ix], np.array(cats)[p_cat_ix]
    pm = np.array([sub2cat[s] for s in ps])
    f = lambda t, p, a: f1_score(t, p, average=a, zero_division=0)  # noqa: E731
    return {"sub_macro_f1": f(y_sub, ps, "macro"), "sub_weighted_f1": f(y_sub, ps, "weighted"),
            "sub_acc": accuracy_score(y_sub, ps),
            "cat_macro_f1": f(y_cat, pc, "macro"), "cat_weighted_f1": f(y_cat, pc, "weighted"),
            "cat_acc": accuracy_score(y_cat, pc),
            "catmap_macro_f1": f(y_cat, pm, "macro"), "catmap_acc": accuracy_score(y_cat, pm)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="models/hing-roberta")
    ap.add_argument("--data", default="v1", help="v1 = app index (hybrid); other = in-memory BM25 over its TRAIN rows")
    args = ap.parse_args()
    run = Path(args.run)
    cache = run / "fusion"
    cache.mkdir(exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    log_lines: list[str] = []

    def log(m: str) -> None:
        print(m, flush=True)
        log_lines.append(m)

    meta = json.loads((run / "labels.json").read_text(encoding="utf-8"))
    subs, cats = meta["subs"], meta["cats"]
    sub_ix, cat_ix = {s: i for i, s in enumerate(subs)}, {c: i for i, c in enumerate(cats)}
    sub2cat = {s: s.split("/")[0] for s in subs}
    sub_to_cat_ix = np.array([cat_ix[sub2cat[s]] for s in subs])

    train, val, test, _, _, _ = load_data(False, None, 42, args.data)
    sparse = "hybrid" if args.data == "v1" else "bm25"
    if args.data == "v1":
        docs = json.loads(Path("data/i4c_cyberguard/index/docs.json").read_text(encoding="utf-8"))
        doc_ids = docs["ids"]
        lab = pd.read_csv("data/i4c_cyberguard/labeled.csv", usecols=["id", TEXT, SUB], dtype={TEXT: str})
        lab["id"] = lab["id"].astype(str)
        lab = lab.set_index("id")
        doc_text = lab.loc[doc_ids, TEXT].fillna("").tolist()
        doc_lab = np.array([sub_ix[s] for s in lab.loc[doc_ids, SUB]])
    else:  # every TRAIN row of this dataset (val/test never indexed)
        doc_ids = [str(i) for i in range(len(train))]
        doc_text = train[TEXT].fillna("").tolist()
        doc_lab = np.array([sub_ix[s] for s in train[SUB]])
    id_pos = {d: i for i, d in enumerate(doc_ids)}

    # ---- 1. model probabilities + vectors (cached)
    if not (cache / "test_ps.npy").exists():
        tok = AutoTokenizer.from_pretrained(run / "tokenizer")
        model = TwoHeadClassifier(meta.get("model", "l3cube-pune/hing-roberta"), len(subs), len(cats))
        model.load_state_dict(torch.load(run / "best.pt", map_location="cpu"))
        model.to(device).eval()
        for name, texts in [("val", val[TEXT].tolist()), ("test", test[TEXT].tolist()), ("docs", doc_text)]:
            t0 = time.time()
            ps, pc, vec = model_outputs(model, tok, texts, device)
            np.save(cache / f"{name}_vec.npy", vec.astype(np.float16))
            if name != "docs":
                np.save(cache / f"{name}_ps.npy", ps)
                np.save(cache / f"{name}_pc.npy", pc)
            log(f"model outputs {name}: {len(texts):,} rows in {time.time() - t0:.0f}s")
        del model
        torch.cuda.empty_cache()

    # ---- 2. neighbours (cached)
    for name, frame in [("val", val), ("test", test)]:
        f = cache / f"{name}_hybrid.json"
        if not f.exists():
            t0 = time.time()
            if sparse == "hybrid":
                nb = hybrid_neighbours(frame[TEXT].tolist())
            else:
                nb = [[(str(i), s) for i, s in hits] for hits in bm25_neighbours(doc_text, frame[TEXT].tolist())]
            f.write_text(json.dumps(nb), encoding="utf-8")
            log(f"{sparse} retrieval {name}: {len(frame):,} queries in {time.time() - t0:.0f}s")
        f = cache / f"{name}_ftemb_idx.npy"
        if not f.exists():
            i, s = ftemb_neighbours(np.load(cache / f"{name}_vec.npy").astype(np.float32),
                                    np.load(cache / "docs_vec.npy").astype(np.float32), device)
            np.save(f, i)
            np.save(cache / f"{name}_ftemb_sim.npy", s)
            log(f"ftemb retrieval {name}: done")

    def load_split(name: str, frame: pd.DataFrame) -> dict:
        hy = json.loads((cache / f"{name}_hybrid.json").read_text(encoding="utf-8"))
        K = max(KS)
        hy_lab = np.zeros((len(hy), K), dtype=int)
        hy_w = np.zeros((len(hy), K), dtype=np.float32)
        for r, hits in enumerate(hy):
            for j, (d, s) in enumerate(hits[:K]):
                hy_lab[r, j], hy_w[r, j] = doc_lab[id_pos[d]], s
        fi = np.load(cache / f"{name}_ftemb_idx.npy")
        return {"ps": np.load(cache / f"{name}_ps.npy"), "pc": np.load(cache / f"{name}_pc.npy"),
                "hy_lab": hy_lab, "hy_w": hy_w, "ft_lab": doc_lab[fi],
                "ft_sim": np.load(cache / f"{name}_ftemb_sim.npy"),
                "y_sub": frame[SUB].to_numpy(), "y_cat": frame[CAT].to_numpy()}

    V, T = load_split("val", val), load_split("test", test)

    def rag_probs(S: dict, src: str, k: int, tau: float):
        if src == "hybrid":
            p = vote(S["hy_lab"], S["hy_w"], k, len(subs))
        else:
            p = vote(S["ft_lab"], np.exp((S["ft_sim"] - 1) / tau), k, len(subs))
        pc = np.zeros((len(p), len(cats)), dtype=np.float32)
        np.add.at(pc.T, sub_to_cat_ix, p.T)
        return p, pc

    def evaluate(S: dict, cfg: dict) -> dict:
        """cfg: alpha (model weight), src, k, tau, level ('sub' or 'cat')."""
        rp, rc = rag_probs(S, cfg["src"], cfg["k"], cfg["tau"]) if cfg["alpha"] < 1 else (0, 0)
        ps = cfg["alpha"] * S["ps"] + (1 - cfg["alpha"]) * rp
        pc = cfg["alpha"] * S["pc"] + (1 - cfg["alpha"]) * rc
        return metrics(S["y_sub"], S["y_cat"], ps.argmax(1), pc.argmax(1), subs, cats, sub2cat)

    # ---- 3. tune on VAL, score TEST once per chosen configuration
    rows = []
    base = {"alpha": 1.0, "src": "-", "k": 0, "tau": 0}
    rows.append(("fine-tuned model alone", base, base))
    for src in ["hybrid", "ftemb"]:
        shown = sparse if src == "hybrid" else src
        taus = TAUS if src == "ftemb" else [0]
        grid = [{"alpha": a, "src": src, "k": k, "tau": t} for a, k, t in itertools.product(ALPHAS, KS, taus)]
        res = [(g, evaluate(V, g)) for g in grid]
        best_sub = max(res, key=lambda x: x[1]["sub_macro_f1"])[0]
        best_cat = max(res, key=lambda x: x[1]["cat_macro_f1"])[0]
        rag_only = max([r for r in res if r[0]["alpha"] == 0], key=lambda x: x[1]["sub_macro_f1"])[0]
        rows.append((f"RAG vote alone ({shown})", rag_only, rag_only))
        rows.append((f"model + RAG ({shown})", best_sub, best_cat))
        best_acc = max(res, key=lambda x: x[1]["sub_acc"])[0]       # IIT-K's headline metric is accuracy
        best_cacc = max(res, key=lambda x: x[1]["cat_acc"])[0]
        rows.append((f"model + RAG ({shown}) [acc-tuned]", best_acc, best_cacc))
        (cache / f"val_grid_{src}.csv").write_text(
            pd.DataFrame([{**g, **m} for g, m in res]).to_csv(index=False), encoding="utf-8")

    log("")
    log("RAG FUSION (late fusion of fine-tuned model + retrieved TRAIN cases). Tuned on VAL, TEST scored once.")
    log(f"VAL {len(val):,} rows, TEST {len(test):,} rows, index {len(doc_ids):,} TRAIN complaints")
    log("")
    hdr = f"{'system':30s} {'config (sub | cat)':38s} | {'VAL subF1':>9s} | " \
          f"{'TEST subF1':>10s} {'sub wF1':>7s} {'sub acc':>7s} | {'catF1':>6s} {'cat wF1':>7s} {'cat acc':>7s}"
    log(hdr)
    log("-" * len(hdr))
    out = []
    for name, cs, cc in rows:
        vs, ts, tc = evaluate(V, cs), evaluate(T, cs), evaluate(T, cc)
        desc = lambda c: "-" if c["src"] == "-" else f"a={c['alpha']} k={c['k']}" + (  # noqa: E731
            f" t={c['tau']}" if c["src"] == "ftemb" else "")
        log(f"{name:30s} {desc(cs) + ' | ' + desc(cc):38s} | {vs['sub_macro_f1']:9.4f} | "
            f"{ts['sub_macro_f1']:10.4f} {ts['sub_weighted_f1']:7.4f} {ts['sub_acc']:7.4f} | "
            f"{tc['cat_macro_f1']:6.4f} {tc['cat_weighted_f1']:7.4f} {tc['cat_acc']:7.4f}")
        out.append({"system": name, "sub_cfg": cs, "cat_cfg": cc, "val_sub": vs, "test_sub": ts, "test_cat": tc})
    log("")
    log("a = weight of the model (1 = model only, 0 = RAG vote only); k = similar cases; t = vote temperature.")
    log("category columns use the category head fused with the neighbours' categories, tuned on VAL cat macro-F1 "
        "([acc-tuned] rows: both tuned on VAL accuracy instead).")
    (cache / "fusion_results.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    (cache / "fusion_report.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
