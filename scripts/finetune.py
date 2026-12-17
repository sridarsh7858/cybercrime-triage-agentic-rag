"""Fine-tune MuRIL (or another HF encoder) to classify complaints: 29 sub-types AND 13 categories at once.

Model: one shared encoder (google/muril-base-cased) + two small heads (multi-task):
    [CLS] vector -> dropout -> Linear(768, 29)  sub-type head   (main task, picks the checkpoint)
                 -> dropout -> Linear(768, 13)  category head   (helper task, also scored)
    loss = CE_sub + 0.5 * CE_cat, both with sqrt-inverse-frequency class weights.

Fits a 4 GB GPU (RTX 3050 laptop):
    - word-embedding table frozen (MuRIL: 151M of its 237M params are the 197k-token vocab);
      the 12 transformer layers + heads (~86M params) are trained
    - bf16 autocast, gradient checkpointing, batch 8 x grad-accum 4 = effective batch 32
    - dynamic padding, max 256 tokens (median complaint ~52 words, p90 ~150)

Data rules (same as the baselines): train on TRAIN (+ augmented rows with --aug), choose the epoch
on VAL macro-F1 (sub-type), early-stop after --patience epochs without gain, then score TEST ONCE
with the best checkpoint. Input is the complaint text only (text_norm).

Usage (from the project root):
    uv run python scripts/finetune.py                      # full run, no augmentation
    uv run python scripts/finetune.py --aug                # + train-only augmented rows
    uv run python scripts/finetune.py --limit 400 --epochs 1 --no-test   # smoke test
Resume after a crash / closed terminal (continues from the last saved point, at most --ckpt-every batches back):
    uv run python scripts/finetune.py --resume            (add --aug if the run used it)
Unattended, restarting automatically after a crash:
    powershell -ExecutionPolicy Bypass -File scripts/train_until_done.ps1        (add -Aug for the --aug run)
Output: models/<run-name>/  best.pt, last.pt (resume state), labels.json, tokenizer/, train.log, val_history.csv,
        test_report.txt, test_per_class.csv, test_predictions.csv
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, f1_score
from torch import nn
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup

DATA_DIR = Path("data/i4c_cyberguard")
TEXT, SUB, CAT = "text_norm", "label_sub", "label_cat"


# ---------------------------------------------------------------- model
class TwoHeadClassifier(nn.Module):
    def __init__(self, name: str, n_sub: int, n_cat: int, dropout: float = 0.1):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(name)
        hidden = self.encoder.config.hidden_size
        self.drop = nn.Dropout(dropout)
        self.sub_head = nn.Linear(hidden, n_sub)
        self.cat_head = nn.Linear(hidden, n_cat)

    def forward(self, input_ids, attention_mask):
        out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        cls = self.drop(out.last_hidden_state[:, 0])
        return self.sub_head(cls), self.cat_head(cls)


# ---------------------------------------------------------------- data
def load_data(use_aug: bool, limit: int | None, seed: int, version: str = "v1", aug_file: str = "aug_rows.csv"):
    suffix = "" if version == "v1" else f"_{version}"
    df = pd.read_csv(DATA_DIR / f"labeled{suffix}.csv", dtype={"text": str, TEXT: str})
    df = df.merge(pd.read_csv(DATA_DIR / f"split{suffix}.csv"), on="id")
    df[TEXT] = df[TEXT].fillna("")
    train = df[df["split"] == "train"]
    val, test = df[df["split"] == "val"], df[df["split"] == "test"]
    n_aug = 0
    if use_aug:
        aug = pd.read_csv(DATA_DIR / "augmented" / aug_file, dtype={TEXT: str})
        aug = aug[[TEXT, SUB, CAT]].dropna()
        n_aug = len(aug)
        train = pd.concat([train[[TEXT, SUB, CAT]], aug], ignore_index=True)
    if limit:
        train = train.sample(min(limit, len(train)), random_state=seed)
        val = val.sample(min(limit, len(val)), random_state=seed)
        test = test.sample(min(limit, len(test)), random_state=seed)
    subs = sorted(df[SUB].unique())
    cats = sorted(df[CAT].unique())
    return train, val, test, subs, cats, n_aug


def encode(tok, frame: pd.DataFrame, sub_ix: dict, cat_ix: dict, max_len: int) -> list[dict]:
    enc = tok(frame[TEXT].tolist(), truncation=True, max_length=max_len)
    ys = frame[SUB].map(sub_ix).to_numpy()
    yc = frame[CAT].map(cat_ix).to_numpy()
    return [{"ids": enc["input_ids"][i], "ys": int(ys[i]), "yc": int(yc[i])} for i in range(len(frame))]


def batches(items: list[dict], bs: int, pad_id: int, shuffle: bool, rng: np.random.Generator):
    order = rng.permutation(len(items)) if shuffle else np.argsort([len(x["ids"]) for x in items])
    for s in range(0, len(order), bs):
        chunk = [items[i] for i in order[s:s + bs]]
        L = max(len(x["ids"]) for x in chunk)
        ids = torch.full((len(chunk), L), pad_id, dtype=torch.long)
        mask = torch.zeros((len(chunk), L), dtype=torch.long)
        for j, x in enumerate(chunk):
            ids[j, :len(x["ids"])] = torch.tensor(x["ids"])
            mask[j, :len(x["ids"])] = 1
        yield (ids, mask, torch.tensor([x["ys"] for x in chunk]), torch.tensor([x["yc"] for x in chunk]),
               order[s:s + bs])


def class_weights(y: pd.Series, labels: list[str]) -> torch.Tensor:
    counts = y.value_counts().reindex(labels).fillna(1).to_numpy(dtype=float)
    w = 1.0 / np.sqrt(counts)
    return torch.tensor(w / w.mean(), dtype=torch.float)


# ---------------------------------------------------------------- eval
@torch.no_grad()
def predict(model, items, bs, pad_id, device):
    model.eval()
    ps, pc = np.zeros(len(items), dtype=int), np.zeros(len(items), dtype=int)
    for ids, mask, _, _, idx in batches(items, bs, pad_id, False, None):
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
            ls, lc = model(ids.to(device), mask.to(device))
        ps[idx] = ls.argmax(-1).cpu().numpy()
        pc[idx] = lc.argmax(-1).cpu().numpy()
    model.train()
    return ps, pc


def scores(frame: pd.DataFrame, ps, pc, subs, cats) -> dict:
    ys, yc = frame[SUB].to_numpy(), frame[CAT].to_numpy()
    p_sub = np.array(subs)[ps]
    p_cat_head = np.array(cats)[pc]
    p_cat_map = np.array([s.split("/")[0] for s in p_sub])
    f = lambda t, p, avg: f1_score(t, p, average=avg, zero_division=0)  # noqa: E731
    return {
        "sub_macro_f1": f(ys, p_sub, "macro"), "sub_weighted_f1": f(ys, p_sub, "weighted"),
        "sub_acc": accuracy_score(ys, p_sub),
        "cat_macro_f1": f(yc, p_cat_head, "macro"), "cat_weighted_f1": f(yc, p_cat_head, "weighted"),
        "cat_acc": accuracy_score(yc, p_cat_head),
        "catmap_macro_f1": f(yc, p_cat_map, "macro"), "catmap_acc": accuracy_score(yc, p_cat_map),
    }


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="l3cube-pune/hing-roberta")
    ap.add_argument("--aug", action="store_true", help="add train-only augmented rows")
    ap.add_argument("--aug-file", default="aug_rows.csv",
                    help="file in data/i4c_cyberguard/augmented/ (aug_rows.csv = Llama, aug_rows_claude.csv = Claude)")
    ap.add_argument("--data", default="v1", choices=["v1", "v2", "iitk"],
                    help="v1 = 13 categories / 29 subs (real complaints only); v2 = + synthetic cyber_attack (14 / 36)")
    ap.add_argument("--epochs", type=int, default=5, help="max epochs (early stopping decides)")
    ap.add_argument("--patience", type=int, default=1)
    ap.add_argument("--lr", type=float, default=3e-5, help="encoder learning rate")
    ap.add_argument("--head-lr", type=float, default=1e-3, help="learning rate of the 2 new heads")
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--accum", type=int, default=4, help="gradient accumulation: effective batch = bs x accum = 32")
    ap.add_argument("--ckpt-every", type=int, default=2000, help="save a mid-epoch resume point every N batches")
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--cat-weight", type=float, default=0.5)
    ap.add_argument("--limit", type=int, default=None, help="subsample (smoke test)")
    ap.add_argument("--no-test", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--name", default=None)
    ap.add_argument("--resume", action="store_true",
                    help="continue an interrupted run from its last finished epoch (last.pt, or best.pt + val_history.csv)")
    args = ap.parse_args()

    if torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(0.85)   # leave room for Windows / display on a 4 GB card
    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    name = args.name or (args.model.split("/")[-1] + ("" if args.data == "v1" else f"_{args.data}") + ("_aug" if args.aug else "")
                         + ("_smoke" if args.limit else ""))
    out = Path("models") / name
    out.mkdir(parents=True, exist_ok=True)
    logf = open(out / "train.log", "a", encoding="utf-8")

    def log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    train, val, test, subs, cats, n_aug = load_data(args.aug, args.limit, args.seed, args.data, args.aug_file)
    sub_ix, cat_ix = {s: i for i, s in enumerate(subs)}, {c: i for i, c in enumerate(cats)}
    log(f"device {device} | model {args.model} | train {len(train):,} (aug {n_aug}) | val {len(val):,} | "
        f"test {len(test):,} | {len(subs)} subs, {len(cats)} cats | args {vars(args)}")

    tok = AutoTokenizer.from_pretrained(args.model)
    tr_items = encode(tok, train, sub_ix, cat_ix, args.max_len)
    va_items = encode(tok, val, sub_ix, cat_ix, args.max_len)
    lens = np.array([len(x["ids"]) for x in tr_items])
    log(f"tokens/complaint: median {np.median(lens):.0f}, p90 {np.percentile(lens, 90):.0f}, "
        f"truncated at {args.max_len}: {(lens >= args.max_len).mean():.1%}")

    model = TwoHeadClassifier(args.model, len(subs), len(cats))
    emb = model.encoder.get_input_embeddings()
    emb.weight.requires_grad_(False)                                     # freeze vocab table
    emb.weight.data = emb.weight.data.to(torch.bfloat16)                 # frozen, so keep it in 16-bit: -0.4 GB
    model.encoder.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.to(device)
    n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
    n_all = sum(p.numel() for p in model.parameters())
    log(f"params: {n_all / 1e6:.0f}M total, {n_train / 1e6:.0f}M trained")

    loss_sub = nn.CrossEntropyLoss(weight=class_weights(train[SUB], subs).to(device))
    loss_cat = nn.CrossEntropyLoss(weight=class_weights(train[CAT], cats).to(device))
    # new (random) heads learn faster than the pre-trained encoder
    head_params = list(model.sub_head.parameters()) + list(model.cat_head.parameters())
    enc_params = [p for p in model.encoder.parameters() if p.requires_grad]
    opt = torch.optim.AdamW([{"params": enc_params, "lr": args.lr},
                             {"params": head_params, "lr": args.head_lr}], weight_decay=0.01)
    steps_per_epoch = math.ceil(len(tr_items) / args.bs / args.accum)
    sched = get_linear_schedule_with_warmup(opt, int(0.1 * steps_per_epoch * args.epochs),
                                            steps_per_epoch * args.epochs)

    history, best, bad, start_epoch, skip = [], -1.0, 0, 1, 0
    if args.resume:
        if (out / "last.pt").exists():
            ck = torch.load(out / "last.pt", map_location="cpu", weights_only=False)  # CPU first: 4 GB GPU
            if ck.get("bs", args.bs) != args.bs:
                raise SystemExit(f"last.pt was saved with --bs {ck['bs']}; resume with the same --bs")
            model.load_state_dict(ck["model"])
            opt.load_state_dict(ck["opt"])
            sched.load_state_dict(ck["sched"])
            history, best, bad = ck["history"], ck["best"], ck["bad"]
            skip = ck.get("batch_done", 0)
            start_epoch = ck["epoch"] + (0 if skip else 1)
            del ck
            if device == "cuda":
                torch.cuda.empty_cache()
            log(f"RESUME from last.pt: best so far {best:.4f}, starting epoch {start_epoch} at batch {skip + 1}")
        elif (out / "best.pt").exists() and (out / "val_history.csv").exists():
            # older run without last.pt: weights of the last finished epoch (= best.pt when it improved
            # every epoch), optimizer moments start fresh, LR schedule fast-forwarded to the same point
            history = pd.read_csv(out / "val_history.csv").to_dict("records")
            if history[-1]["sub_macro_f1"] < max(h["sub_macro_f1"] for h in history):
                raise SystemExit("last epoch was not the best one; cannot resume without last.pt")
            model.load_state_dict(torch.load(out / "best.pt", map_location="cpu"))
            start_epoch = len(history) + 1
            for _ in range(steps_per_epoch * len(history)):
                sched.step()
            best = max(h["sub_macro_f1"] for h in history)
            log(f"RESUME from best.pt (no optimizer state saved): epochs 1-{len(history)} done, best {best:.4f}, "
                f"AdamW moments reset, LR schedule fast-forwarded, starting epoch {start_epoch}")
        else:
            log(f"nothing to resume in {out}: starting a fresh run")
    for _ in range(start_epoch - 1):          # same shuffle order as an uninterrupted run
        rng.permutation(len(tr_items))
    def save_last(epoch: int, batch_done: int) -> None:
        tmp = out / "last.pt.tmp"
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "epoch": epoch, "batch_done": batch_done, "bs": args.bs,
                    "best": best, "bad": bad, "history": history}, tmp)
        tmp.replace(out / "last.pt")                 # atomic: a crash while saving keeps the old file

    t_start = time.time()
    for epoch in range(start_epoch, args.epochs + 1):
        model.train()
        running, n_seen, t_ep, done_here = 0.0, 0, time.time(), 0
        n_batches = math.ceil(len(tr_items) / args.bs)
        for b, (ids, mask, ys, yc, _) in enumerate(batches(tr_items, args.bs, tok.pad_token_id, True, rng), 1):
            if b <= skip:                            # resumed mid-epoch: these batches were already trained
                continue
            done_here += 1
            ids, mask, ys, yc = ids.to(device), mask.to(device), ys.to(device), yc.to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
                ls, lc = model(ids, mask)
            loss = loss_sub(ls.float(), ys) + args.cat_weight * loss_cat(lc.float(), yc)
            (loss / args.accum).backward()
            running += loss.item()
            n_seen += 1
            if b % args.accum == 0 or b == n_batches:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad(set_to_none=True)
            if args.ckpt_every and b % args.ckpt_every == 0 and b % args.accum == 0 and b < n_batches:
                save_last(epoch, b)
            if b % 200 == 0 or b == n_batches:
                el = time.time() - t_ep
                eta = el / done_here * (n_batches - b)
                mem = torch.cuda.max_memory_allocated() / 2**30 if device == "cuda" else 0
                res = torch.cuda.memory_reserved() / 2**30 if device == "cuda" else 0
                log(f"epoch {epoch} batch {b}/{n_batches} | loss {running / n_seen:.4f} | "
                    f"{done_here / el:.1f} batch/s | epoch ETA {eta / 60:.0f} min | GPU peak {mem:.2f} GB, "
                    f"reserved {res:.2f} GB")
                running, n_seen = 0.0, 0

        skip = 0
        opt.zero_grad(set_to_none=True)
        if device == "cuda":
            torch.cuda.empty_cache()              # hand cached training blocks back before eval
        ps, pc = predict(model, va_items, args.bs, tok.pad_token_id, device)
        if device == "cuda":
            torch.cuda.empty_cache()              # and the eval blocks back before training resumes
        s = scores(val, ps, pc, subs, cats)
        s["epoch"], s["minutes"] = epoch, round((time.time() - t_ep) / 60, 1)
        history.append(s)
        pd.DataFrame(history).to_csv(out / "val_history.csv", index=False)
        log("VAL " + " | ".join(f"{k} {v:.4f}" if isinstance(v, float) else f"{k} {v}" for k, v in s.items()))
        if s["sub_macro_f1"] > best:
            best, bad = s["sub_macro_f1"], 0
            torch.save(model.state_dict(), out / "best.pt")
            log(f"new best val sub macro-F1 {best:.4f} -> saved best.pt")
        else:
            bad += 1
        save_last(epoch, 0)
        if bad > args.patience:
            log(f"early stop: no gain for {bad} epochs")
            break

    tok.save_pretrained(out / "tokenizer")
    (out / "labels.json").write_text(json.dumps({"model": args.model, "subs": subs, "cats": cats,
                                                 "max_len": args.max_len}, indent=1), encoding="utf-8")
    log(f"training done in {(time.time() - t_start) / 60:.0f} min, best val sub macro-F1 {best:.4f}")

    if args.no_test:
        return
    # ---- TEST, once, with the best checkpoint
    model.load_state_dict(torch.load(out / "best.pt", map_location="cpu"))
    te_items = encode(tok, test, sub_ix, cat_ix, args.max_len)
    if device == "cuda":
        torch.cuda.empty_cache()
    ps, pc = predict(model, te_items, args.bs, tok.pad_token_id, device)
    s = scores(test, ps, pc, subs, cats)
    p_sub = np.array(subs)[ps]
    # the 4 reporting views used for the baselines
    views = {}
    # the IIT-K replica has no is_boilerplate / is_catch_all columns: skip those views there
    view_masks = [("all", np.ones(len(test), bool))]
    if "is_boilerplate" in test.columns:
        view_masks.append(("no_boiler", ~test["is_boilerplate"].to_numpy()))
    for view, mask in view_masks:
        views[f"sub_macro_f1_{view}"] = f1_score(test[SUB][mask], p_sub[mask], average="macro", zero_division=0)
        if "is_catch_all" not in test.columns:
            continue
        m2 = mask & ~test["is_catch_all"].to_numpy()
        real = [l for l in subs if not l.startswith("other_cyber_crime")]
        views[f"sub_macro_f1_{view}_no_other"] = f1_score(test[SUB][m2], p_sub[m2], labels=real,
                                                         average="macro", zero_division=0)
    lines = [f"TEST ({len(test):,} rows), best checkpoint, model {args.model}, data={args.data}, aug={args.aug}", ""]
    lines += [f"{k:24s} {v:.4f}" for k, v in {**s, **views}.items()]
    if (test[CAT] == "cyber_attack").any():
        real = (test[CAT] != "cyber_attack").to_numpy()
        s_real = scores(test[real], ps[real], pc[real], subs, cats)
        lines += ["", f"REAL complaints only (synthetic cyber_attack rows removed, {real.sum():,} rows):"]
        lines += [f"{k:24s} {v:.4f}" for k, v in s_real.items()]
        lines += ["", f"cyber_attack rows only ({(~real).sum():,}, synthetic, random split -> optimistic):"]
        lines += [f"{k:24s} {v:.4f}" for k, v in scores(test[~real], ps[~real], pc[~real], subs, cats).items()]
    lines += ["", "(cat_* = category head; catmap_* = sub-type prediction mapped to its category)",
              "TF-IDF+LogReg test reference: sub macro-F1 0.301, weighted 0.476, acc 0.462; "
              "category (mapped) weighted 0.655, acc 0.651"]
    (out / "test_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    per = f1_score(test[SUB], p_sub, labels=subs, average=None, zero_division=0)
    pd.DataFrame({"label": subs, "f1": per, "support_test": test[SUB].value_counts().reindex(subs).fillna(0).astype(int)}) \
        .sort_values("f1", ascending=False).to_csv(out / "test_per_class.csv", index=False)
    pd.DataFrame({"id": test["id"], "true_sub": test[SUB], "pred_sub": p_sub, "true_cat": test[CAT],
                  "pred_cat": np.array(cats)[pc]}).to_csv(out / "test_predictions.csv", index=False)
    log("\n".join(lines))


if __name__ == "__main__":
    import os
    import traceback
    try:
        main()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        # a CUDA error is "sticky": a normal exit can hang while still holding GPU memory,
        # so leave immediately (scripts/train_until_done.ps1 then restarts with --resume)
        os._exit(1)
