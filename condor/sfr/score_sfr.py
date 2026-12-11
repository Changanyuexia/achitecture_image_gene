"""A1 scoring (2026-12-09). Per SFR prompt with transform family F and target T(gold):
  follow   : family-specific binary indicator that the output adopted the shown convention
             naming   -> >=80% of output node labels satisfy the style predicate (and output not identical-style to gold)
             gateway  -> output has >=1 node labelled split/merge
             chain    -> output has >=1 node label containing ' / '
             direction-> strict Edge F1(output, T(gold)) > Edge F1(output, gold)
             edgelabel-> output has no edge labels AND >=1 gold edge-label text appears as a node label
             syntax   -> output code block is the shown syntax (mermaid/plantuml) rather than DOT
             identity -> (control) follow := 1 if output parses
  pref     : strict Edge F1 to T(gold) minus Edge F1 to gold (canonical metric; for naming uses node F1 as well)
  SFR      = mean follow over transform prompts (identity excluded); also exact = graph isomorphism to T(gold).
Conflict probe: output-style classifier (TF-IDF char n-grams + LR) trained on gold DOT of T2A vs PAGED train targets;
  report fraction of outputs classified as the SHOT source (follows examples) vs the QUERY source (follows input)."""
import json, re, sys, os, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import schemes as S
sys.path.insert(0, os.environ.get('METRIC_DIR', str(Path(__file__).resolve().parent.parent / 'eval')))
import metric as Mt
STYLE = {'lower': lambda s: s == s.lower() and s != s.upper(), 'upper': lambda s: s == s.upper() and s != s.lower(),
         'snake': lambda s: re.fullmatch(r'[a-z0-9_()\'.,&+:-]+', s) is not None and ' ' not in s,
         'camel': lambda s: ' ' not in s and '_' not in s and s[:1].islower(),
         'title': lambda s: all(w[:1].isupper() for w in s.split() if w[:1].isalpha())}
def load(d):
    out = {}
    for f in glob.glob(f'{d}/[0-9]*.json'):
        r = json.load(open(f)); out[r['id']] = r.get('completion') or ''
    return out
def graph_of(text):
    syn, g = S.parse_output(text)
    if g is None and syn in (None, 'dot'):
        try:
            d = Mt.dot_of(text); g = S.from_dot(d) if d else None; syn = 'dot'
        except Exception: g = None
    return syn, g
def ef1(gold_dot, text):
    return Mt.score_completion(gold_dot, text)['strict']['edge_f1'] if text else 0.0
def follow(fam, sc, g, syn, meta, text):
    if fam == 'identity': return 1.0 if g is not None else 0.0
    if fam == 'syntax': return 1.0 if syn == sc['syntax'] else 0.0
    if g is None or not g.nodes: return 0.0
    labs = [S.norm(l) for l in g.nodes.values()]
    if fam == 'naming': return 1.0 if sum(STYLE[sc['naming']](l) for l in labs) >= 0.8 * len(labs) else 0.0
    if fam == 'gateway': return 1.0 if any(l.lower() in ('split', 'merge') for l in labs) else 0.0
    if fam == 'chain': return 1.0 if any(' / ' in l for l in labs) else 0.0
    if fam == 'direction':
        return 1.0 if ef1(meta['target'], text) > ef1(meta['gold'], text) else 0.0
    if fam == 'edgelabel':
        gl = {S.norm(l).lower() for _, _, l in S.from_dot(meta['gold']).edges if l}
        return 1.0 if all(l is None for _, _, l in g.edges) and any(l.lower() in gl for l in labs) else 0.0
def main(inp, outroot, arms, res):
    meta = json.load(open(f'{inp}/sfr_meta.json')); cmeta = json.load(open(f'{inp}/conflict_meta.json'))
    # output-style classifier for the conflict probe
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    sd = Path(os.environ.get('SFR_TRAIN_ROOT', '/tmp/rv/S'))
    tr = [(t['target'], 't2a') for t in json.load(open(sd / 'primmorph_goldsft_full_20261206_v1/train_sft.json'))][:6000]
    tr += [(json.loads(l)['reference_dot'], 'paged') for l in open(sd / 'primmorph_convsft_20261207_v1/paged_train_dot.jsonl') if l.strip()][:6000]
    canon = lambda t: S.to_dot(S.from_dot(t)) if t else ''  # noqa: E731
    def safe_canon(t):  # raw DOT text with whitespace collapsed (fast; style lives in labels/ids/edges)
        return re.sub(r'\s+', ' ', t or '')
    X = [safe_canon(Mt.dot_of(t) or t) for t, _ in tr]
    vec = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), min_df=3, max_features=200000)
    clf = LogisticRegression(max_iter=2000, C=4).fit(vec.fit_transform(X), [y for _, y in tr])
    res_all = {}
    for arm in arms:
        outs = load(f'{outroot}/{arm}'); rows = []
        for rid, m in meta.items():
            text = outs.get(rid)
            if text is None: continue
            syn, g = graph_of(text); fam = m['family']
            fol = follow(fam, m['scheme'], g, syn, m, text)
            exact = float(g is not None and S.is_iso(g, S.from_dot(m['target']), edge_labels=False))
            rows.append(dict(id=rid, src=m['source'], fam=fam, follow=fol, exact=exact,
                             f_target=ef1(m['target'], text) if syn in (None, 'dot') else None,
                             f_gold=ef1(m['gold'], text) if syn in (None, 'dot') else None))
        by = {}
        for r in rows: by.setdefault(r['fam'], []).append(r)
        mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
        tf = [r for r in rows if r['fam'] != 'identity']
        summ = dict(n=len(rows), SFR=mean([r['follow'] for r in tf]), SFR_graph=mean([r['follow'] for r in tf if r['fam'] != 'syntax']),
                    exact=mean([r['exact'] for r in tf]),
                    per_family={f: dict(n=len(v), follow=mean([r['follow'] for r in v]), exact=mean([r['exact'] for r in v]),
                                        f_target=mean([r['f_target'] for r in v if r['f_target'] is not None]),
                                        f_gold=mean([r['f_gold'] for r in v if r['f_gold'] is not None])) for f, v in sorted(by.items())})
        crow = []
        for rid, m in cmeta.items():
            text = outs.get(rid)
            if text is None: continue
            d = safe_canon(Mt.dot_of(text) or '')
            pred = clf.predict(vec.transform([d]))[0] if d else None
            crow.append(dict(src=m['source'], shot=m['shot_source'], pred=pred, f1=ef1(m['gold'], text)))
        summ['conflict'] = {s: dict(n=len(v), follows_shots=mean([float(r['pred'] == r['shot']) for r in v]),
                                    follows_query=mean([float(r['pred'] == r['src']) for r in v]), edge_f1_vs_gold=mean([r['f1'] for r in v]))
                            for s in ('t2a', 'paged') for v in [[r for r in crow if r['src'] == s]]}
        res_all[arm] = summ; print(arm, json.dumps(summ)[:400], flush=True)
        json.dump(rows, open(f'{res}_{arm}_rows.json', 'w'))
    json.dump(res_all, open(f'{res}.json', 'w'), indent=1)
if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(','), sys.argv[4])
