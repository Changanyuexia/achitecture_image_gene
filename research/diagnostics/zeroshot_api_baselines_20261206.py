"""Closed-model zero-shot DOT baselines via OpenRouter, 2026-12-06 (task 3b).
Same instruction prefix as every RSI round / holdout runner, temperature 0, one call per item, no retries
except one transport retry; every failure stays in the denominator. Key is read from .env.openrouter by the
shared client and never printed. Each call appended to spend_ledger.jsonl; stops at --cap-usd.
Usage: zeroshot_api_baselines_20261206.py --model openai/gpt-4o --set holdout100|dev40 [--cap-usd 20] [--workers 6]
Outputs: research/results/primmorph_zeroshot_api_20261206_v1/<set>/<model_slug>/{k:03d}.json (completion field)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dataset_build/flowchart/src'))
OUT = ROOT / 'research/results/primmorph_zeroshot_api_20261206_v1'
LEDGER = OUT / 'spend_ledger.jsonl'
SETS = {'holdout100': ROOT / 'research/results/primmorph_rsi_holdout100_20261206_v1/bundle/inputs.json',
        'dev40': ROOT / 'research/results/primmorph_bestofn_dev40_20261205_v1/bundle/inputs.json'}
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
LOCK = threading.Lock()


def load_env():
    for line in (ROOT / '.env.openrouter').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def spent():
    return sum(json.loads(x).get('usd', 0.0) for x in LEDGER.read_text().splitlines() if x.strip()) if LEDGER.exists() else 0.0


def one(args, k, row, out):
    path = out / f'{k:03d}.json'
    if path.exists():
        return
    with LOCK:
        if spent() >= args.cap_usd:
            return
    from openrouter_client import chat_completion, extract_text_content
    rec = dict(index=k, id=row['id'], model=args.model)
    entry = dict(tag=f'{args.set}:{k}', model=args.model, t=time.time())
    t0 = time.monotonic()
    for attempt in range(2):
        try:
            resp = chat_completion(model=args.model, messages=[{'role': 'user', 'content': PREFIX + row['description']}],
                                   temperature=0.0, max_tokens=args.max_tokens)
            u = resp.get('usage') or {}
            entry.update(status='ok', prompt_tokens=u.get('prompt_tokens'), completion_tokens=u.get('completion_tokens'),
                         usd=float(u['cost']) if u.get('cost') is not None else 0.0, served_model=resp.get('model'),
                         reasoning_tokens=(u.get('completion_tokens_details') or {}).get('reasoning_tokens'))
            fin = (resp.get('choices') or [{}])[0].get('finish_reason')
            rec.update(status='ok', completion=extract_text_content(resp) or '', finish_reason=fin, served_model=resp.get('model'))
            break
        except Exception as exc:  # message only, never headers/keys
            entry.update(status='error', error=f'{type(exc).__name__}: {str(exc)[:200]}', usd=0.0)
            rec.update(status='error', error=entry['error'], completion='')
            time.sleep(3)
    entry['seconds'] = rec['seconds'] = time.monotonic() - t0
    with LOCK:
        with LEDGER.open('a') as f:
            f.write(json.dumps(entry) + '\n')
    path.write_text(json.dumps(rec, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True); ap.add_argument('--set', required=True, choices=SETS)
    ap.add_argument('--cap-usd', type=float, default=20.0); ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--max-tokens', type=int, default=8000)
    args = ap.parse_args()
    load_env()
    if args.model.startswith(('google/', 'anthropic/', 'openai/gpt-6')):  # these reject reasoning effort 'none'
        os.environ['OPENROUTER_DISABLE_REASONING'] = '0'
    rows = json.loads(SETS[args.set].read_text())
    out = OUT / args.set / args.model.replace('/', '_'); out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(lambda kr: one(args, kr[0], kr[1], out), enumerate(rows)))
    done = [json.loads(p.read_text()) for p in sorted(out.glob('[0-9][0-9][0-9].json'))]
    print(json.dumps(dict(model=args.model, set=args.set, n=len(rows), written=len(done),
                          ok=sum(d['status'] == 'ok' for d in done), spent_total=round(spent(), 4))))


if __name__ == '__main__':
    main()
