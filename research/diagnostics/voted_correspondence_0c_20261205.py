"""Step 0c (2026-12-05): vote-stabilised, order-canonicalised GPT-5.6 correspondence for the equivalence-aware
reward. Same prompt text, model, relation rules, thresholds, items and synthetic subset as 0b. Changes only:
  * canonical input: required components sorted; draft nodes sorted by (label, id) and shown under neutral ids
    N1..Nk (mapped back afterwards), so node-id renaming / statement order cannot change the prompt;
  * K=5 samples at temperature 0.7; a (component, node) pair is kept if it appears in >= 3 of 5 valid samples,
    and (primary) only from samples whose quote occurs verbatim in the description.
Gate (pre-declared): AUC(C2 vs C1+C3) >= .75 AND synthetic legal-change invariance >= .90.
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import re
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'dataset_build/flowchart/src'))
from research.diagnostics import equivalence_aware_reward_20261205 as R  # noqa: E402
from research.diagnostics import validate_equivalence_reward_20261205 as V  # noqa: E402
from research.diagnostics import anchored_correspondence_0b_20261205 as B  # noqa: E402

OUT = ROOT / 'research/results/primmorph_equivalence_reward_0c_20261205_v1'
K, VOTE, TEMP, CAP = 5, 3, 0.7, 8.0
LOCK = threading.Lock()


def spent():
    p = OUT / 'spend_ledger.jsonl'
    return sum(json.loads(x)['usd'] for x in p.read_text().splitlines()) if p.exists() else 0.0


def one_call(prompt, tag):
    from openrouter_client import chat_completion, extract_text_content
    with LOCK:
        if spent() >= CAP:
            return None, dict(tag=tag, status='cap_skip', usd=0.0)
    entry, t0 = dict(tag=tag, model=B.MODEL, t=time.time()), time.monotonic()
    try:
        resp = chat_completion(model=B.MODEL, messages=[{'role': 'user', 'content': prompt}], temperature=TEMP, max_tokens=3000)
        u = resp.get('usage') or {}
        entry.update(status='ok', prompt_tokens=u.get('prompt_tokens'), completion_tokens=u.get('completion_tokens'),
                     usd=float(u['cost']) if u.get('cost') is not None else
                     (u.get('prompt_tokens', 0) * B.IN_PRICE + u.get('completion_tokens', 0) * B.OUT_PRICE) / 1e6)
        text = extract_text_content(resp)
    except Exception as exc:
        entry.update(status='error', error=f'{type(exc).__name__}: {str(exc)[:200]}', usd=0.0); text = None
    entry['seconds'] = time.monotonic() - t0
    with LOCK, (OUT / 'spend_ledger.jsonl').open('a') as f:
        f.write(json.dumps(entry) + '\n')
    return text, entry


def canonical(req, graph):
    order = sorted(graph.labels, key=lambda v: (R.tokens(graph.labels[v]), graph.labels[v], v))
    neutral = {v: f'N{i + 1}' for i, v in enumerate(order)}
    prompt = B.PROMPT % (req.description, '\n'.join('- ' + e for e in sorted(req.entities)),
                         '\n'.join(f'{neutral[v]}: {graph.labels[v]}' for v in order))
    return prompt, {n: v for v, n in neutral.items()}


def voted_mapping(req, graph, tag, pool):
    prompt, back = canonical(req, graph)
    results = list(pool.map(lambda i: one_call(prompt, f'{tag}#{i}'), range(K)))
    desc = B.norm(req.description)
    samples = []
    for text, entry in results:
        try:
            m = json.loads(re.search(r'\{.*\}', text or '', re.S).group(0))['mapping']
            samples.append(dict(status='valid', mapping=m))
        except Exception:
            samples.append(dict(status='invalid'))
    votes = {'strict': Counter(), 'all': Counter()}
    for s in samples:
        if s['status'] != 'valid':
            continue
        pairs = {'strict': set(), 'all': set()}
        for m in s['mapping']:
            e = m.get('component')
            if e not in req.entities:
                continue
            ok = bool(m.get('quote')) and B.norm(m['quote']) in desc
            for n in m.get('nodes') or []:
                v = back.get(str(n))
                if v is None:
                    continue
                pairs['all'].add((e, v))
                if ok:
                    pairs['strict'].add((e, v))
        for mode in votes:
            votes[mode].update(pairs[mode])
    rec = dict(tag=tag, samples=samples, valid=sum(s['status'] == 'valid' for s in samples),
               kept={mode: sorted([list(p) for p, c in votes[mode].items() if c >= VOTE]) for mode in votes})
    with LOCK, (OUT / 'mappings.jsonl').open('a') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return rec


def reward_kept(req, graph, rec, mode):
    if graph is None:
        return R.reward(req, None)
    ent_nodes, node_ents = defaultdict(set), defaultdict(set)
    for e, v in rec['kept'][mode]:
        ent_nodes[e].add(v); node_ents[v].add(e)
    saved = R.correspond
    R.correspond = lambda q, g: (ent_nodes, node_ents, None)
    try:
        return R.reward(req, graph)
    finally:
        R.correspond = saved


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir(parents=True)
    B.load_env()
    ledger = json.loads(V.LEDGER.read_text()); records = json.loads(V.RECORDS.read_text())
    descs = {r['id']: r['source_description'].replace('|', '\n') for r in records}
    reqs = V.requirement_sets(ledger, descs)
    jobs = []   # (key, req, graph)
    drafts = {}
    for rec in records:
        arm, idx, sid = rec['arm'], int(rec['index']), rec['id']
        dot = V.draft_dot(arm, idx); g = R.parse_dot(dot) if dot else None
        drafts[(arm, idx)] = (sid, g)
        if g is not None:
            jobs.append((f'draft:{arm}:{idx:02d}', reqs[sid], g))
    syn_meta = []
    for r in records:
        if r['arm'] != 'text2arch':
            continue
        idx, desc = int(r['index']), r['source_description'].replace('|', '\n')
        g = R.parse_dot(V.previous.normalize_dot((V.REFS / f'{idx:02d}.dot').read_text().strip().strip('"')))
        req = R.Requirements(sorted(set(g.labels.values())), sorted({(g.labels[u], g.labels[v]) for u, v in g.edges if u != v}), desc)
        jobs.append((f'syn:{idx:02d}:base', req, g))
        for name, t in V.transforms(g, desc, random.Random(f'{idx}:0:20261205')).items():
            syn_meta.append((idx, name, req, t))
            if t is not None:
                jobs.append((f'syn:{idx:02d}:{name}', req, t))
    maps = {}
    with ThreadPoolExecutor(5) as inner, ThreadPoolExecutor(4) as outer:
        for (tag, req, g), rec in zip(jobs, outer.map(lambda j: voted_mapping(j[1], j[2], j[0], inner), jobs)):
            maps[tag] = rec
    items = []
    for (arm, idx), (sid, g) in drafts.items():
        rel = {m: ({(r['source'], r['target']): r for r in reward_kept(reqs[sid], g, maps[f'draft:{arm}:{idx:02d}'], m)['relations']}
                   if g is not None else {}) for m in ('strict', 'all')}
        for row in ledger:
            if row['arm'] != arm or int(row['index']) != idx or row.get('ref_source') is None:
                continue
            key = (row['ref_source'], row['ref_target'])
            it = dict(arm=arm, index=idx, ref=list(key), cls=row['cls'])
            for m in ('strict', 'all'):
                v = rel[m].get(key)
                it[m], it[m + '_verdict'] = (v['score'], v['verdict']) if v else (None, None)
            items.append(it)
    item_summary = {}
    for m in ('strict', 'all'):
        val = lambda c: [i[m] for i in items if i['cls'] == c and i[m] is not None]
        item_summary[m] = dict(auc_C2_vs_C1C3=V.auc(val('C2'), val('C1') + val('C3')), auc_C2_vs_C3=V.auc(val('C2'), val('C3')),
                               auc_C2_vs_C1=V.auc(val('C2'), val('C1')),
                               mean={c: (sum(val(c)) / len(val(c)) if val(c) else None) for c in ('C1', 'C2', 'C3', 'satisfied_direct')},
                               verdicts={c: dict(Counter(i[m + '_verdict'] for i in items if i['cls'] == c)) for c in ('C1', 'C2', 'C3')})
    syn = []
    for idx, name, req, t in syn_meta:
        if t is None:
            syn.append(dict(index=idx, transform=name, status='not_applicable')); continue
        b = maps[f'syn:{idx:02d}:base']
        # base graph is the parsed reference; recover it from the job list
        gref = next(j[2] for j in jobs if j[0] == f'syn:{idx:02d}:base')
        row = dict(index=idx, transform=name, status='ok', lexical_delta=R.reward(req, t)['reward'] - R.reward(req, gref)['reward'])
        for m in ('strict', 'all'):
            row[m + '_delta'] = reward_kept(req, t, maps[f'syn:{idx:02d}:{name}'], m)['reward'] - reward_kept(req, gref, b, m)['reward']
        syn.append(row)
    syn_summary = {}
    for name in sorted({s['transform'] for s in syn}):
        ok = [s for s in syn if s['transform'] == name and s['status'] == 'ok']
        syn_summary[name] = dict(n=len(ok), **{m: dict(mean=sum(s[m] for s in ok) / len(ok),
                                 invariant_frac=sum(abs(s[m]) <= .02 for s in ok) / len(ok),
                                 drop_frac=sum(s[m] < -.005 for s in ok) / len(ok)) for m in ('lexical_delta', 'strict_delta', 'all_delta')})
    eq = [k for k in syn_summary if k.startswith('equiv_')]; er = [k for k in syn_summary if k.startswith('err_')]
    agg = lambda ks, m, f: sum(syn_summary[k][m][f] * syn_summary[k]['n'] for k in ks) / sum(syn_summary[k]['n'] for k in ks)
    gate = dict(auc_primary=item_summary['strict']['auc_C2_vs_C1C3'],
                invariance_strict=agg(eq, 'strict_delta', 'invariant_frac'), invariance_lexical=agg(eq, 'lexical_delta', 'invariant_frac'),
                error_detection_strict=agg(er, 'strict_delta', 'drop_frac'), error_detection_lexical=agg(er, 'lexical_delta', 'drop_frac'))
    gate['pass'] = bool(gate['auc_primary'] is not None and gate['auc_primary'] >= .75 and gate['invariance_strict'] >= .90)
    L = [json.loads(x) for x in (OUT / 'spend_ledger.jsonl').read_text().splitlines()]
    summary = dict(gate=gate, item=item_summary, synthetic=syn_summary, calls=len(L), call_errors=sum(e['status'] != 'ok' for e in L),
                   invalid_samples=sum(len(r['samples']) - r['valid'] for r in maps.values()), usd=spent(),
                   boundary='Weak single-agent labels, C3 n=4; synthetic rep0 subset; not human gold.')
    (OUT / 'items.json').write_text(json.dumps(items, ensure_ascii=False, indent=1))
    (OUT / 'synthetic.json').write_text(json.dumps(syn, ensure_ascii=False, indent=1))
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(dict(gate=gate, item={m: {k: v for k, v in s.items()} for m, s in item_summary.items()},
                          usd=summary['usd'], calls=summary['calls'], errors=summary['call_errors'],
                          invalid=summary['invalid_samples']), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
