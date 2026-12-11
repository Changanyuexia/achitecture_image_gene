"""A1 inputs (2026-12-09): scheme-following rate (SFR) and conflict probe. CPU only, deterministic (seed 20261209).
SFR set (500 prompts): 300 queries (150 Text2Arch holdout500, 150 PAGED test) x one graph-family transform each
(naming / gateway / chain / direction / edgelabel, 60 each, chosen so it changes the query gold AND each shot), 100
syntax-probe prompts (mermaid / plantuml shots; the instruction still asks for DOT = instruction-vs-example conflict),
100 identity controls. The same transform T is applied to the 3 frozen TF-IDF shots (A3/NEST eval inputs) and to the
gold, giving target T(gold). Shot text format is identical to the frozen prompts (EXAMPLE n / DESCRIPTION / DOT).
Conflict probe (200 prompts): 100 T2A queries with the top-3 PAGED-train shots and 100 PAGED queries with the top-3
Text2Arch-pool shots (TF-IDF over descriptions, same pools and exclusions as the frozen builders).
Writes sfr_inputs.json, conflict_inputs.json and *_meta.json (scheme, target DOT, gold DOT per id)."""
import json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import schemes as S
D = Path(sys.argv[1]); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(20261209); K, SHOT_CHARS = 3, 14000
paper = lambda s: re.split(r'-Figure|-Table', s)[0]  # noqa: E731
def strip(t):
    t = t.strip(); t = re.sub(r'^```(?:dot)?\s*', '', t); t = re.sub(r'\s*```$', '', t); return t.strip()
t2a_train = {t['source']: t for t in json.load(open(D / 'primmorph_goldsft_full_20261206_v1/train_sft.json'))}
ptrain = {r['id']: dict(source=r['id'], description=r['text'], target=r['reference_dot']) for r in
          (json.loads(l) for l in open(D / 'primmorph_convsft_20261207_v1/paged_train_dot.jsonl') if l.strip())}
gold_t2a = {s['id']: s for f in ('primmorph_rsi_holdout100_20261206_v1', 'primmorph_rsi_holdout_ext400_20261206_v1')
            for s in json.load(open(Path(sys.argv[3]) / f / 'holdout_private.json'))}
gold_pg = {r['id']: r['reference_dot'] for r in (json.loads(l) for l in open(Path(sys.argv[3]) / 'primmorph_convsft_20261207_v1/paged_test_dot.jsonl') if l.strip())}
fs = {}
for f in ('primmorph_rag_fewshot_20261207_v1/fs_h100.json', 'primmorph_rag_fewshot_20261207_v1/fs_e400.json', 'primmorph_convsft_20261207_v1/fs_paged_test.json'):
    for r in json.load(open(D / f)):
        fs[r['id']] = r
def gold_dot(qid):
    if qid in gold_pg: return gold_pg[qid]
    s = gold_t2a[qid]; return s['dot'].strip().strip('"').replace('|', '\n').replace('\\n', '\n')
def shot_rows(qid):
    return [(t2a_train.get(src) or ptrain.get(src)) for src in fs[qid]['shot_sources']]
def safe_graph(dot):
    try: g = S.from_dot(dot); return g if g.nodes else None
    except Exception: return None
def shots_text(rows, scheme):
    txt, n = '', 0
    for r in rows:
        g = safe_graph(strip(r['target']))
        if g is None: return None
        s = dict(S.IDENTITY, **scheme); code = S.EMIT[s['syntax']](S.apply(g, s))
        block = f'EXAMPLE {n + 1}\nDESCRIPTION:\n{r["description"].strip()}\nDOT:\n{code}\n\n'
        if n and len(txt) + len(block) > SHOT_CHARS: break
        txt += block; n += 1
    return txt
FAMS = ['naming', 'gateway', 'chain', 'direction', 'edgelabel']
t2a_ids = sorted(gold_t2a); pg_ids = sorted(gold_pg); rng.shuffle(t2a_ids); rng.shuffle(pg_ids)
def pick_scheme(fam, g, shots):
    opts = [o for o in S.FAMILIES[fam] if o != S.IDENTITY[fam]]; rng.shuffle(opts)
    for o in opts:
        sc = {fam: o}
        if fam == 'naming':
            ok = S.apply(g, sc).nodes != g.nodes and sum(S.apply(x, sc).nodes != x.nodes for x in shots) >= 2
        else:
            ok = S.applicable(g, sc) and sum(S.applicable(x, sc) for x in shots) >= 1  # gold must change; >=1 shot shows it
        if ok: return sc
    return None
sfr, meta = [], {}
pools = {'t2a': list(t2a_ids), 'paged': list(pg_ids)}   # an id is removed only when used (failed schemes keep it)
plan = [(src, fam) for fam in FAMS for src in ('t2a', 'paged') if not (fam == 'edgelabel' and src == 'paged') for _ in range(30)] + \
       [(src, 'syntax') for src in ('t2a', 'paged') for _ in range(50)] + [(src, 'identity') for src in ('t2a', 'paged') for _ in range(50)]
skipped = {}; cache = {}
def prep(qid):
    if qid not in cache:
        g = safe_graph(gold_dot(qid)); rows = shot_rows(qid)
        sg = None if g is None or any(r is None for r in rows) else [safe_graph(strip(r['target'])) for r in rows]
        cache[qid] = None if sg is None or any(x is None for x in sg) else (g, rows, sg)
    return cache[qid]
for src, fam in plan:
    found = None
    for qid in pools[src]:
        p = prep(qid)
        if p is None: continue
        g, rows, sg = p
        if fam == 'identity': sc = {}
        elif fam == 'syntax': sc = {'syntax': rng.choice(['mermaid', 'plantuml'])}
        else:
            sc = pick_scheme(fam, g, sg)
            if sc is None: continue
        txt = shots_text(rows, sc)
        if txt is None: continue
        found = (qid, g, sc, txt); break
    if found is None:
        skipped[(src, fam)] = skipped.get((src, fam), 0) + 1; continue
    qid, g, sc, txt = found; pools[src].remove(qid)
    rid = f'sfr_{len(sfr):03d}'
    sfr.append(dict(id=rid, description=fs[qid]['description'], shots=txt))
    meta[rid] = dict(qid=qid, source=src, family=fam, scheme=sc, gold=S.to_dot(g), target=S.to_dot(S.apply(g, sc)))
skipped = {f'{k[0]}:{k[1]}': v for k, v in skipped.items()}
json.dump(sfr, open(OUT / 'sfr_inputs.json', 'w'), ensure_ascii=False); json.dump(meta, open(OUT / 'sfr_meta.json', 'w'), ensure_ascii=False)
print('sfr', len(sfr), 'unfilled slots', skipped, 'unparsable queries', sum(v is None for v in cache.values()))
# conflict probe
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
hold = list(gold_t2a.values()); hp = {paper(r['id']) for r in hold}; hd = {fs[r['id']]['description'].strip() for r in hold if r['id'] in fs}
t2a_pool = [t for t in t2a_train.values() if paper(t['source']) not in hp and t['description'].strip() not in hd]
pg_pool = list(ptrain.values())
def topk(q, pool):
    v = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=400000)
    X = v.fit_transform([p['description'] for p in pool]); Q = v.transform(q)
    return [[pool[j] for j in linear_kernel(Q[i], X).ravel().argsort()[::-1][:K]] for i in range(len(q))]
cq_t = pools['t2a'][:100]; cq_p = pools['paged'][:100]
conf, cmeta = [], {}
for qids, pool, src, shot_src in ((cq_t, pg_pool, 't2a', 'paged'), (cq_p, t2a_pool, 'paged', 't2a')):
    for qid, rows in zip(qids, topk([fs[q]['description'] for q in qids], pool)):
        txt = shots_text(rows, {})
        if txt is None: continue
        rid = f'cf_{len(conf):03d}'; conf.append(dict(id=rid, description=fs[qid]['description'], shots=txt))
        cmeta[rid] = dict(qid=qid, source=src, shot_source=shot_src, gold=gold_dot(qid))
json.dump(conf, open(OUT / 'conflict_inputs.json', 'w'), ensure_ascii=False); json.dump(cmeta, open(OUT / 'conflict_meta.json', 'w'), ensure_ascii=False)
print('conflict', len(conf))
