"""GPT-4o (OpenRouter) arm of the DiagramGen zero-shot transfer (2026-12-06): same two prompt modes as
diagramgen_transfer_runner.py (dot44: RSI DOT PREFIX + expanded_query; native270: expanded_query alone), temperature 0,
max_tokens 4000, one call per item (+1 transport retry). Spend appended to the shared zero-shot spend_ledger.jsonl; stops
at --cap-usd (total over that ledger). Key read by the shared client from .env.openrouter, never printed.
Writes research/results/primmorph_diagramgen_transfer_20261206_v1/remote_out/<model_slug>/<mode>/{k:03d}.json."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import zeroshot_api_baselines_20261206 as Z  # noqa: E402

T = ROOT / 'research/results/primmorph_diagramgen_transfer_20261206_v1'


def one(model, mode, r, out, cap):
    path = out / f"{r['k']:03d}.json"
    if path.exists():
        return
    with Z.LOCK:
        if Z.spent() >= cap:
            return
    from openrouter_client import chat_completion, extract_text_content
    content = Z.PREFIX + r['expanded_query'] if mode == 'dot44' else r['expanded_query']
    rec = dict(k=r['k'], id=r['id'], mode=mode, model=model); entry = dict(tag=f"diagramgen-{mode}:{r['k']}", model=model, t=time.time())
    t0 = time.monotonic()
    for _ in range(2):
        try:
            resp = chat_completion(model=model, messages=[{'role': 'user', 'content': content}], temperature=0.0, max_tokens=4000)
            u = resp.get('usage') or {}
            entry.update(status='ok', prompt_tokens=u.get('prompt_tokens'), completion_tokens=u.get('completion_tokens'),
                         usd=float(u['cost']) if u.get('cost') is not None else 0.0, served_model=resp.get('model'))
            rec.update(status='ok', completion=extract_text_content(resp) or '',
                       finish_reason=(resp.get('choices') or [{}])[0].get('finish_reason'))
            break
        except Exception as exc:
            entry.update(status='error', error=f'{type(exc).__name__}: {str(exc)[:200]}', usd=0.0)
            rec.update(status='error', error=entry['error'], completion=''); time.sleep(3)
    entry['seconds'] = rec['seconds'] = time.monotonic() - t0
    with Z.LOCK:
        with Z.LEDGER.open('a') as f:
            f.write(json.dumps(entry) + '\n')
    path.write_text(json.dumps(rec, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--model', default='openai/gpt-4o'); ap.add_argument('--cap-usd', type=float, default=39.0)
    args = ap.parse_args(); Z.load_env()
    rows = json.loads((T / 'bundle/inputs.json').read_text())
    for mode, items in (('dot44', [r for r in rows if r['lang'] == 'dot']), ('native270', rows)):
        out = T / 'remote_out' / args.model.replace('/', '_') / mode; out.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(lambda r: one(args.model, mode, r, out, args.cap_usd), items))
        print(mode, len(list(out.glob('[0-9][0-9][0-9].json'))), 'spent_total', round(Z.spent(), 3), flush=True)


if __name__ == '__main__':
    main()
