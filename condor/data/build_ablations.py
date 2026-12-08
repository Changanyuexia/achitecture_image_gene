"""CONDOR ablation inputs (2026-12-08). Derived ONLY from the frozen convsft_20261207_v1 files (train_M1.json and the
card/shot eval inputs), so every arm differs from M1 in exactly one factor.
  A3  : M1 rows minus card (shots only)                     eval: rag_fewshot fs_h100/fs_e400 + convsft fs_paged_test
  A7  : M1 rows, TF-IDF shots replaced by RANDOM same-dataset shots (same K=3, same char cap, self/identical excluded)
        eval: card + random shots (pools = same pools as TF-IDF: T2A train minus holdout500 papers/descs; PAGED train)
  A9a : M1 card+shots, PAGED rows x1 (no branch oversampling)       eval = M1 inputs
  A9b : M1 card+shots, PAGED branched x2, others x1                 eval = M1 inputs
  A11 : train_M1.json unchanged, init = base instead of gfull       eval = M1 inputs (no new file)
Inference-only on the frozen M1 adapter:
  A6  : card, no shots   -> convsft t2a_h100_card / t2a_e400_card / paged_card (existing, no new file)
  A8k1: card + first retrieved example only (exact prefix of the K=3 string)
  A8k5: card + TF-IDF top-5 (same vectorizer/pool/char cap; checked that its first 3 equal the frozen K=3 sources)
  A12 : M1 card+shots inputs with the convention card reworded (same content, different wording)"""
import json, random, re, sys
from collections import Counter
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

S = Path('/scratch-shared/qmeng1'); C = S / 'primmorph_convsft_20261207_v1'; R = S / 'primmorph_rag_fewshot_20261207_v1'
H = Path(__file__).resolve().parent
SHOT_CHARS, SEED = 14000, 20261208
J = lambda p: json.loads(Path(p).read_text())  # noqa: E731
W = lambda n, d: (H / n).write_text(json.dumps(d, ensure_ascii=False))  # noqa: E731
CARD2 = {  # A12 paraphrase: same rules, different wording/order
    'paged': ('Dataset convention: PAGED business-process graphs. Every step or activity in the text becomes one node whose '
              'label is the short verb phrase from the text. Use a single "START" node for the start event and a single "END" '
              'node for all end events. Gateways (XOR/AND/OR decisions, parallel splits or joins), data objects, actors, lanes '
              'and notes are never nodes. Link each activity straight to every activity that may follow it: several outgoing '
              'edges express a decision or parallel split, several incoming edges express a join, and an edge back to an '
              'earlier activity expresses a loop. Do not add edge labels or attributes.'),
    't2a': ('Dataset convention: Text2Arch technical architecture diagrams. Create one node for every component, module, '
            'layer, operation or data item the description names, and label it with that name as written; if an item '
            'appears several times (e.g. two "Conv" blocks), draw each occurrence as its own node. Edges are directed along '
            'the described data or control flow, from the producer to the consumer. Labels stay short; only add edge labels '
            'when the description names them.'),
}


def paper(src):
    return re.split(r'-Figure|-Table', src)[0]


def strip(t):
    t = t.strip(); t = re.sub(r'^```(?:dot)?\s*', '', t); t = re.sub(r'\s*```$', '', t)
    return t.strip()


def fmt(chosen):
    txt, srcs = '', []
    for p in chosen:
        block = f'EXAMPLE {len(srcs) + 1}\nDESCRIPTION:\n{p["description"].strip()}\nDOT:\n{strip(p["target"])}\n\n'
        if srcs and len(txt) + len(block) > SHOT_CHARS:
            break
        txt += block; srcs.append(p['source'])
    return txt, srcs


def tfidf_order(qdescs, pool):
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=400000)
    X = vec.fit_transform([p['description'] for p in pool]); Q = vec.transform(qdescs)
    return [linear_kernel(Q[i], X).ravel().argsort()[::-1] for i in range(len(qdescs))]


def topk(qdescs, pool, k):
    out = []
    for d, order in zip(qdescs, tfidf_order(qdescs, pool)):
        chosen = []
        for j in order:
            if len(chosen) == k: break
            if pool[j]['description'].strip() == d.strip(): continue
            chosen.append(pool[j])
        out.append(fmt(chosen))
    return out


def randk(qdescs, pool, k, rng):
    out = []
    for d in qdescs:
        chosen = []
        while len(chosen) < k:
            p = pool[rng.randrange(len(pool))]
            if p['description'].strip() == d.strip() or p in chosen: continue
            chosen.append(p)
        out.append(fmt(chosen))
    return out


def main():
    rng = random.Random(SEED)
    m1 = J(C / 'train_M1.json')
    pg = [json.loads(l) for l in (C / 'paged_train_dot.jsonl').read_text().splitlines() if l.strip()]
    ptrain = [dict(source=r['id'], description=r['text'], target='```dot\n' + r['reference_dot'].strip() + '\n```') for r in pg]
    ng = {r['id']: r['n_gateways'] for r in pg}
    t2a = J(S / 'primmorph_goldsft_full_20261206_v1/train_sft.json')
    hold = J(S / 'primmorph_rsi_holdout100_20261206_v1/inputs.json') + J(S / 'primmorph_rsi_holdout_ext400_20261206_v1/inputs.json')
    hp, hd = {paper(r['id']) for r in hold}, {r['description'].strip() for r in hold}
    t2a_pool = [t for t in t2a if paper(t['source']) not in hp and t['description'].strip() not in hd]
    pools = {'paged': ptrain, 't2a': t2a_pool}
    # A3
    W('train_A3.json', [{k: v for k, v in r.items() if k != 'card'} for r in m1])
    # A7: one random shot string per unique (dataset, source), reused for its oversampled copies (as in M1)
    uniq = sorted({(r['dataset'], r['source']) for r in m1}); desc = {(r['dataset'], r['source']): r['description'] for r in m1}
    rs = {}
    for ds in ('paged', 't2a'):
        keys = [u for u in uniq if u[0] == ds]
        for u, (txt, src) in zip(keys, randk([desc[u] for u in keys], pools[ds], 3, rng)):
            assert u[1] not in src; rs[u] = txt
    W('train_A7.json', [dict(r, shots=rs[(r['dataset'], r['source'])]) for r in m1])
    # A9: rebuild the oversampling from the unique M1 rows (card+shots unchanged)
    base = {}
    for r in m1: base.setdefault((r['dataset'], r['source']), r)
    t2a_rows = [r for r in m1 if r['dataset'] == 't2a']
    psrc = sorted(s for d, s in base if d == 'paged')
    for name, mult in (('A9a', lambda s: 1), ('A9b', lambda s: 2 if ng[s] > 0 else 1)):
        rows = [base[('paged', s)] for s in psrc for _ in range(mult(s))] + t2a_rows
        random.Random(SEED).shuffle(rows); W(f'train_{name}.json', rows)
    # eval inputs
    ev = {'h100': C / 'fs_t2a_h100_card.json', 'e400': C / 'fs_t2a_e400_card.json', 'paged': C / 'fs_paged_card.json'}
    ds_of = {'h100': 't2a', 'e400': 't2a', 'paged': 'paged'}
    stats = {}
    for sp, f in ev.items():
        rows = J(f); ds = ds_of[sp]
        # A7 random shots
        rr = randk([r['description'] for r in rows], pools[ds], 3, rng)
        W(f'A7_{sp}.json', [dict(r, shots=t, shot_sources=s) for r, (t, s) in zip(rows, rr)])
        # A8 K=1: exact prefix of the frozen K=3 string
        k1 = [dict(r, shots=r['shots'].split('EXAMPLE 2\n')[0], shot_sources=r['shot_sources'][:1]) for r in rows]
        assert all(x['shots'].startswith('EXAMPLE 1\n') and 'EXAMPLE 2' not in x['shots'] for x in k1)
        W(f'A8k1_{sp}.json', k1)
        # A8 K=5
        k5 = topk([r['description'] for r in rows], pools[ds], 5)
        agree = sum(s[:len(r['shot_sources'])] == r['shot_sources'] for r, (_, s) in zip(rows, k5))
        W(f'A8k5_{sp}.json', [dict(r, shots=t, shot_sources=s) for r, (t, s) in zip(rows, k5)])
        # A12 reworded card
        W(f'A12_{sp}.json', [dict(r, card=CARD2[ds]) for r in rows])
        stats[sp] = dict(n=len(rows), k5_prefix_agrees_with_frozen_k3=agree, k5_mean_shots=sum(len(s) for _, s in k5) / len(k5))
    for sp, f in (('h100', R / 'fs_h100.json'), ('e400', R / 'fs_e400.json'), ('paged', C / 'fs_paged_test.json')):
        stats[sp]['A3_eval_src'] = str(f)
    stats['train'] = {n: len(J(H / f'train_{n}.json')) for n in ('A3', 'A7', 'A9a', 'A9b')}
    stats['train_M1'] = len(m1); stats['M1_rows_by_ds'] = Counter(r['dataset'] for r in m1)
    print(json.dumps(stats, indent=1))


if __name__ == '__main__':
    main()
