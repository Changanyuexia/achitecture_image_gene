"""API stages for requirement_eval_bestofn_20261205 (extract / generate / judge) with a hard USD cap.

Reuses research.diagnostics.source_requirements_contract (prompt + strict parser) for extraction and
dataset_build/flowchart/src/openrouter_client.chat_completion for transport. The key is read from
.env.openrouter by the client and is never logged. Every call (success or failure) is appended to a
ledger; failures stay in the denominator. `--dry-run` makes no network call and only estimates tokens.

Usage (after a valid key is in .env.openrouter):
  python research/diagnostics/requirement_eval_api_20261205.py extract --split development \
      --model <pinned id> --in-price <USD/Mtok> --out-price <USD/Mtok> --cap-usd 60 [--dry-run]
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'dataset_build/flowchart/src'))
from research.diagnostics import source_requirements_contract as contract  # noqa: E402

SRC = ROOT / 'research/results/primmorph_requirement_eval_sources_20261205_v1'
OUT = ROOT / 'research/results/primmorph_requirement_eval_api_20261205_v1'
LEDGER = OUT / 'spend_ledger.jsonl'

GEN_PROMPT = ('Write a Graphviz DOT digraph for the architecture diagram described below. Use one node per '
              'component, directed edges for data/control flow, and subgraph clusters only where the text '
              'describes groups. Output only the DOT code.\n\nDESCRIPTION:\n')
JUDGE_PROMPT = '''You are checking whether a DIAGRAM (Graphviz DOT) satisfies requirements extracted from a DESCRIPTION.
A requirement is satisfied if the diagram expresses it under ANY reasonable representation: aliases or abbreviations,
a coarser node that clearly stands for the named components, finer nodes that together realise it, or a directed path
through intermediate nodes whose roles are consistent with the description. It is NOT satisfied if the relation is
missing, reversed, or only reachable through nodes that play a contradicting role. Use "unclear" only when the
diagram genuinely cannot be decided.
Return only JSON: {"judgments":[{"id":int,"verdict":"satisfied|unsatisfied|unclear","diagram_evidence":"node ids or edge"}],
"faithfulness_1to5":int}
'''


def load_env():
    # Some endpoints (e.g. claude-sonnet-5.5) reject reasoning effort "none"; send no reasoning field instead.
    os.environ.setdefault('OPENROUTER_DISABLE_REASONING', '0')
    path = ROOT / '.env.openrouter'
    for line in path.read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def spent():
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(x).get('usd', 0.0) for x in LEDGER.read_text().splitlines() if x.strip())


def call(model, prompt, args, max_tokens, tag):
    est_in = len(prompt) / 4
    if args.dry_run:
        usd = (est_in * args.in_price + max_tokens * 0.6 * args.out_price) / 1e6
        return None, dict(tag=tag, dry_run=True, est_in=est_in, usd_estimate=usd)
    if spent() >= args.cap_usd:
        raise SystemExit(f'USD cap reached ({spent():.2f} >= {args.cap_usd}); stopping without further calls')
    from openrouter_client import chat_completion, extract_text_content
    t0, entry = time.monotonic(), dict(tag=tag, model=model, t=time.time())
    try:
        resp = chat_completion(model=model, messages=[{'role': 'user', 'content': prompt}],
                               temperature=0.0, max_tokens=max_tokens)
        usage = resp.get('usage') or {}
        pin, pout = usage.get('prompt_tokens', est_in), usage.get('completion_tokens', max_tokens)
        entry.update(status='ok', prompt_tokens=pin, completion_tokens=pout,
                     usd=float(usage['cost']) if usage.get('cost') is not None else (pin * args.in_price + pout * args.out_price) / 1e6,
                     usd_source='openrouter_usage' if usage.get('cost') is not None else 'pinned_price',
                     reasoning_tokens=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens'),
                     served_model=resp.get('model'))
        text = extract_text_content(resp)
    except Exception as exc:  # retained in denominator; message only, never headers/keys
        entry.update(status='error', error=f'{type(exc).__name__}: {str(exc)[:200]}', usd=0.0)
        text = None
    entry['seconds'] = time.monotonic() - t0
    with LEDGER.open('a') as f:
        f.write(json.dumps(entry) + '\n')
    return text, entry


def sources(split):
    rows = json.loads((SRC / 'private_sources.json').read_text())
    return [r for r in rows if r['split'] == split]


def extract(args):
    out = OUT / f'requirements_{args.split}_{args.model.replace("/", "_")}.jsonl'
    done = {json.loads(x)['id'] for x in out.read_text().splitlines()} if out.exists() else set()
    total = 0.0
    for r in sources(args.split):
        if r['id'] in done:
            continue
        desc = r['raw']['Cleaned Description'].replace('||', '\n').strip()
        text, entry = call(args.model, contract.prompt(desc), args, 3000, f'extract:{r["id"]}')
        if args.dry_run:
            total += entry['usd_estimate']; continue
        rec = dict(id=r['id'], split=r['split'], ledger=entry, raw=text)
        try:
            rec['parsed'] = contract.parse(text, desc) if text else None
            rec['status'] = 'valid' if text else 'call_failed'
        except Exception as exc:
            rec.update(status='invalid', error=f'{type(exc).__name__}: {exc}')
        with out.open('a') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    if args.dry_run:
        print(json.dumps(dict(stage='extract', split=args.split, sources=len(sources(args.split)), usd_estimate=round(total, 2))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=('extract',))
    ap.add_argument('--split', choices=('development', 'confirmation'), required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--in-price', type=float, required=True, help='USD per million input tokens (pinned at run time)')
    ap.add_argument('--out-price', type=float, required=True, help='USD per million output tokens')
    ap.add_argument('--cap-usd', type=float, default=60.0)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    if args.split == 'confirmation' and not (SRC / 'confirmation_unlocked.json').exists():
        raise SystemExit('confirmation locked: write confirmation_unlocked.json only after all prompts/gates are frozen')
    if not args.dry_run:
        load_env()
    OUT.mkdir(exist_ok=True)
    {'extract': extract}[args.stage](args)


if __name__ == '__main__':
    main()
