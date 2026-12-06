"""Step 0b (2026-12-05): replace the lexical entity->node correspondence of equivalence_aware_reward_20261205 with
a text-anchored LLM correspondence (openai/gpt-5.6-terra via OpenRouter). Everything else (relation rules,
admissible paths, penalties, weights, thresholds) is unchanged. The mapper sees only the DESCRIPTION, the required
component names and the draft node labels -- never draft edges, the reference graph or the review labels.

Primary (pre-declared): mappings are kept only if their quote occurs verbatim (whitespace-normalised) in the
description. Secondary: all returned mappings. Gate: AUC(C2 vs C1+C3) >= .75 on the 24 newTest12 drafts AND
synthetic invariance (rep 0 subset) not worse than the lexical reward on the same subset.
Ledger with hard cap; failures stay in the denominator.
"""
from collections import defaultdict
import json
import os
from pathlib import Path
import random
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'dataset_build/flowchart/src'))
from research.diagnostics import equivalence_aware_reward_20261205 as R  # noqa: E402
from research.diagnostics import validate_equivalence_reward_20261205 as V  # noqa: E402

OUT = ROOT / 'research/results/primmorph_equivalence_reward_0b_20261205_v1'
MODEL, IN_PRICE, OUT_PRICE, CAP = 'openai/gpt-5.6-terra', 2.0, 12.0, 5.0
PROMPT = '''You map components required by a DESCRIPTION to the nodes of a DRAFT diagram.
For each REQUIRED COMPONENT, list the ids of draft nodes that represent it: the same thing under another name or
abbreviation, a coarser node that clearly contains it, or several finer nodes that together realise it. One node may
represent several components. Use [] if no node represents it. Decide from the names and the DESCRIPTION only.
For each non-empty mapping give the shortest verbatim quote from the DESCRIPTION that identifies the component.
Return only JSON: {"mapping":[{"component":"...","nodes":["id",...],"quote":"..."}]}

DESCRIPTION:
%s

REQUIRED COMPONENTS:
%s

DRAFT NODES (id: label):
%s
'''


def load_env():
    for line in (ROOT / '.env.openrouter').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip())


def spent():
    p = OUT / 'spend_ledger.jsonl'
    return sum(json.loads(x)['usd'] for x in p.read_text().splitlines()) if p.exists() else 0.0


def call(prompt, tag):
    from openrouter_client import chat_completion, extract_text_content
    if spent() >= CAP:
        raise SystemExit('cap reached')
    entry, t0 = dict(tag=tag, model=MODEL, t=time.time()), time.monotonic()
    try:
        resp = chat_completion(model=MODEL, messages=[{'role': 'user', 'content': prompt}], temperature=0.0, max_tokens=3000)
        u = resp.get('usage') or {}
        entry.update(status='ok', prompt_tokens=u.get('prompt_tokens'), completion_tokens=u.get('completion_tokens'),
                     usd=float(u['cost']) if u.get('cost') is not None else
                     (u.get('prompt_tokens', 0) * IN_PRICE + u.get('completion_tokens', 0) * OUT_PRICE) / 1e6)
        text = extract_text_content(resp)
    except Exception as exc:
        entry.update(status='error', error=f'{type(exc).__name__}: {str(exc)[:200]}', usd=0.0); text = None
    entry['seconds'] = time.monotonic() - t0
    with (OUT / 'spend_ledger.jsonl').open('a') as f:
        f.write(json.dumps(entry) + '\n')
    return text, entry


def norm(s):
    return re.sub(r'\s+', ' ', s).strip().lower()


def get_mapping(req, graph, tag, cache):
    if tag in cache:
        return cache[tag]
    prompt = PROMPT % (req.description, '\n'.join('- ' + e for e in req.entities),
                       '\n'.join(f'{v}: {lab}' for v, lab in graph.labels.items()))
    text, entry = call(prompt, tag)
    rec = dict(tag=tag, raw=text, ledger=entry)
    try:
        m = re.search(r'\{.*\}', text or '', re.S)
        rec['mapping'] = json.loads(m.group(0))['mapping']
        rec['status'] = 'valid'
    except Exception as exc:
        rec.update(status='invalid', error=f'{type(exc).__name__}', mapping=[])
    with (OUT / 'mappings.jsonl').open('a') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    cache[tag] = rec
    return rec


def to_struct(req, graph, rec, strict):
    desc = norm(req.description)
    ent_nodes, node_ents = defaultdict(set), defaultdict(set)
    for m in rec['mapping']:
        e = m.get('component')
        if e not in req.entities:
            continue
        if strict and (not m.get('quote') or norm(m['quote']) not in desc):
            continue
        for v in m.get('nodes') or []:
            v = str(v)
            if v in graph.labels:
                ent_nodes[e].add(v); node_ents[v].add(e)
    return ent_nodes, node_ents


def reward_with(req, graph, rec, strict):
    if graph is None:
        return R.reward(req, None)
    saved = R.correspond
    R.correspond = lambda q, g: (*to_struct(q, g, rec, strict), None)
    try:
        return R.reward(req, graph)
    finally:
        R.correspond = saved


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir(parents=True)
    load_env()
    cache = {}
    ledger = json.loads(V.LEDGER.read_text()); records = json.loads(V.RECORDS.read_text())
    descs = {r['id']: r['source_description'].replace('|', '\n') for r in records}
    reqs = V.requirement_sets(ledger, descs)
    items = []
    for rec in records:
        arm, idx, sid = rec['arm'], int(rec['index']), rec['id']
        dot = V.draft_dot(arm, idx); g = R.parse_dot(dot) if dot else None
        out = {}
        if g is not None:
            mrec = get_mapping(reqs[sid], g, f'draft:{arm}:{idx:02d}', cache)
            for mode in ('strict', 'all'):
                out[mode] = {(r['source'], r['target']): r for r in reward_with(reqs[sid], g, mrec, mode == 'strict')['relations']}
        for row in ledger:
            if row['arm'] != arm or int(row['index']) != idx or row.get('ref_source') is None:
                continue
            key = (row['ref_source'], row['ref_target'])
            it = dict(arm=arm, index=idx, ref=list(key), cls=row['cls'], parsed=g is not None)
            for mode in ('strict', 'all'):
                v = out.get(mode, {}).get(key)
                it[mode] = v['score'] if v else (0.0 if g is None and key in reqs[sid].relations else None)
                it[mode + '_verdict'] = v['verdict'] if v else None
            items.append(it)
    item_summary = {}
    for mode in ('strict', 'all'):
        val = lambda c: [i[mode] for i in items if i['cls'] == c and i[mode] is not None]
        item_summary[mode] = dict(auc_C2_vs_C1C3=V.auc(val('C2'), val('C1') + val('C3')),
                                  auc_C2_vs_C3=V.auc(val('C2'), val('C3')), auc_C2_vs_C1=V.auc(val('C2'), val('C1')),
                                  mean={c: (sum(val(c)) / len(val(c)) if val(c) else None) for c in ('C1', 'C2', 'C3', 'satisfied_direct')},
                                  n={c: len(val(c)) for c in ('C1', 'C2', 'C3', 'satisfied_direct')},
                                  verdicts={c: dict(__import__('collections').Counter(i[mode + '_verdict'] for i in items if i['cls'] == c))
                                            for c in ('C1', 'C2', 'C3')})
    # synthetic rep-0 subset, same transforms/seeds as step 0
    syn = []
    for r in records:
        if r['arm'] != 'text2arch':
            continue
        idx, desc = int(r['index']), r['source_description'].replace('|', '\n')
        g = R.parse_dot(V.previous.normalize_dot((V.REFS / f'{idx:02d}.dot').read_text().strip().strip('"')))
        req = R.Requirements(sorted(set(g.labels.values())), sorted({(g.labels[u], g.labels[v]) for u, v in g.edges if u != v}), desc)
        base_rec = get_mapping(req, g, f'syn:{idx:02d}:base', cache)
        base = {m: reward_with(req, g, base_rec, m == 'strict')['reward'] for m in ('strict', 'all')}
        lex_base = R.reward(req, g)['reward']
        for name, t in V.transforms(g, desc, random.Random(f'{idx}:0:20261205')).items():
            if t is None:
                syn.append(dict(index=idx, transform=name, status='not_applicable')); continue
            trec = get_mapping(req, t, f'syn:{idx:02d}:{name}', cache)
            row = dict(index=idx, transform=name, status='ok', lexical_delta=R.reward(req, t)['reward'] - lex_base)
            for m in ('strict', 'all'):
                row[m + '_delta'] = reward_with(req, t, trec, m == 'strict')['reward'] - base[m]
            syn.append(row)
    syn_summary = {}
    for name in sorted({s['transform'] for s in syn}):
        ok = [s for s in syn if s['transform'] == name and s['status'] == 'ok']
        d = dict(n=len(ok))
        for m in ('lexical_delta', 'strict_delta', 'all_delta'):
            vals = [s[m] for s in ok]
            if vals:
                d[m] = dict(mean=sum(vals) / len(vals), invariant_frac=sum(abs(v) <= .02 for v in vals) / len(vals),
                            drop_frac=sum(v < -.005 for v in vals) / len(vals))
        syn_summary[name] = d
    eq = [k for k in syn_summary if k.startswith('equiv_')]
    inv = lambda m: sum(syn_summary[k][m]['invariant_frac'] * syn_summary[k]['n'] for k in eq if m in syn_summary[k]) / sum(syn_summary[k]['n'] for k in eq if m in syn_summary[k])
    err = [k for k in syn_summary if k.startswith('err_')]
    det = lambda m: sum(syn_summary[k][m]['drop_frac'] * syn_summary[k]['n'] for k in err) / sum(syn_summary[k]['n'] for k in err)
    gate = dict(auc_primary=item_summary['strict']['auc_C2_vs_C1C3'],
                invariance_lexical=inv('lexical_delta'), invariance_strict=inv('strict_delta'),
                error_detection_lexical=det('lexical_delta'), error_detection_strict=det('strict_delta'))
    gate['pass'] = bool(gate['auc_primary'] is not None and gate['auc_primary'] >= .75 and gate['invariance_strict'] >= gate['invariance_lexical'] - 1e-9)
    ledger_rows = [json.loads(x) for x in (OUT / 'spend_ledger.jsonl').read_text().splitlines()]
    summary = dict(gate=gate, item=item_summary, synthetic=syn_summary, model=MODEL,
                   calls=len(ledger_rows), call_errors=sum(r['status'] != 'ok' for r in ledger_rows),
                   invalid_json=sum(c['status'] != 'valid' for c in cache.values()), usd=spent(),
                   boundary='Labels are single-agent weak reviews, not human gold; C3 n=4. Mapper sees names + description only.')
    (OUT / 'items.json').write_text(json.dumps(items, ensure_ascii=False, indent=1))
    (OUT / 'synthetic.json').write_text(json.dumps(syn, ensure_ascii=False, indent=1))
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(dict(gate=gate, item={m: {k: v for k, v in s.items() if k != 'verdicts'} for m, s in item_summary.items()},
                          verdicts=item_summary['strict']['verdicts'], usd=summary['usd'], calls=summary['calls'],
                          call_errors=summary['call_errors'], invalid=summary['invalid_json']), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
