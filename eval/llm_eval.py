"""Compare language-model providers on your hand-annotated transcripts.

    python -m eval.llm_eval eval/annotations.json
Each provider call costs money or free-tier quota. Nothing is reported that was not run.
"""
import asyncio
import json
import sys
from pathlib import Path

from backend.analysis.embeddings import similarity
from backend.analysis.nlp import evidence
from backend.analysis.tokens import _token, find
from backend.llm.providers import available
from backend.settings import config, load_env
from backend.text import tokenize
from backend.transcription.providers import make_client


def prf(predicted, expected):
    """predicted and expected are sets."""
    hit = len(predicted & expected)
    precision = hit / len(predicted) if predicted else None
    recall = hit / len(expected) if expected else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0 if expected or predicted else None
    return precision, recall, f1


def grammar_sets(tokens, predicted, expected):
    """Token positions covered by each fix; a prediction matches any annotation it overlaps."""
    spans = lambda quotes: [s for s in (find(tokens, q) for q in quotes) if s]
    got, want = spans(predicted), spans(expected)
    overlap = lambda a, b: a[0] <= b[1] and b[0] <= a[1]
    matched = {("hit", i) for i, w in enumerate(want) if any(overlap(w, g) for g in got)}
    false = {("false", i) for i, g in enumerate(got) if not any(overlap(g, w) for w in want)}
    return matched | false, {("hit", i) for i in range(len(want))}, len(false), len(got)


def boundaries(labels):
    """Token indexes where the language changes between English and Hindi."""
    core = [(x["i"], x["lang"]) for x in sorted(labels, key=lambda x: x["i"]) if x["lang"] in ("english", "hindi")]
    return {b[0] for a, b in zip(core, core[1:]) if a[1] != b[1]}


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def weighted(rows, weights):
    """Weighted score per provider. Parts that could not be measured are left out and named."""
    fastest = min((r["latency_ms"] for r in rows.values() if r["latency_ms"]), default=None)
    out = {}
    for name, r in rows.items():
        parts = {"boundary_detection": r["boundary_f1"], "grammar_identification": r["grammar_f1"],
                 "translation": r["translation"], "meaning_preservation": r["meaning"],
                 "json_validity": r["json_validity"], "latency": fastest / r["latency_ms"] if r["latency_ms"] else None}
        used = {k: v for k, v in parts.items() if v is not None}
        total = sum(weights[k] for k in used)
        out[name] = {"score": sum(weights[k] * v for k, v in used.items()) / total if total else None,
                     "not_measured": sorted(set(parts) - set(used))}
    return out


async def run(items, providers, thresholds):
    rows = {}
    for name, provider in providers.items():
        g_pred, g_want, b_pred, b_want = set(), set(), set(), set()
        valid, latency, translation, meaning, false, proposed, failed = [], [], [], [], 0, 0, 0
        for n, item in enumerate(items):
            tokens = [_token(w) for w in tokenize(item["transcript"])]
            for i, t in enumerate(tokens):
                t["i"] = i
            try:
                out = await provider.analyse(item["transcript"], evidence(tokens, thresholds))
            except Exception as problem:
                print(f"{name} item {item['id']}: {problem}")
                failed += 1
                valid.append(0.0)
                continue
            a = out["analysis"].model_dump()
            valid.append(float(out["json_valid_first_time"]))
            latency.append(out["latency_ms"])
            fixes = [p["original"] for p in a["patterns"]]
            got, want, f, p = grammar_sets(tokens, fixes, item.get("grammar", []))
            g_pred |= {(n, *x) for x in got}
            g_want |= {(n, *x) for x in want}
            false, proposed = false + f, proposed + p
            b_pred |= {(n, i) for i in boundaries(a["token_labels"])}
            b_want |= {(n, i) for i in item.get("boundaries", [])}
            if item.get("bridge_reference") and a["bridge"]:
                translation.append(similarity(a["bridge"]["english"], item["bridge_reference"]))
            if item.get("meaning_reference") and a["upgraded_answer"]:
                meaning.append(similarity(a["upgraded_answer"], item["meaning_reference"]))
        gp, gr, gf = prf(g_pred, g_want)
        bp, br, bf = prf(b_pred, b_want)
        rows[name] = {"grammar_precision": gp, "grammar_recall": gr, "grammar_f1": gf,
                      "boundary_precision": bp, "boundary_recall": br, "boundary_f1": bf,
                      "false_correction_rate": false / proposed if proposed else None,
                      "translation": mean(translation), "meaning": mean(meaning), "json_validity": mean(valid),
                      "latency_ms": mean(latency), "failed_items": failed}
    return rows


async def main():
    load_env()
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "eval/annotations.json")
    if not path.exists():
        raise SystemExit(f"No annotations at {path}. Copy eval/annotations.example.json and annotate your own.")
    items = json.loads(path.read_text(encoding="utf-8"))
    async with make_client() as client:
        providers = available(client)
        if not providers:
            raise SystemExit("No provider key in .env")
        rows = await run(items, providers, config("thresholds"))
    scores = weighted(rows, config("llm_eval_weights"))
    print(f"\n{len(items)} annotated transcripts" + (" (too few to choose a model)" if len(items) < 30 else ""))
    print(json.dumps({name: {**rows[name], **scores[name]} for name in rows}, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
