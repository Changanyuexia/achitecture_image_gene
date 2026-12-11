"""T1 cheap control (2026-12-11), no inference: (1) per-family follow / f_target / exact table with 95% CIs (Wilson for
proportions, bootstrap for f_target) from the scored rows; (2) a 'spontaneous rate' estimate: apply each family's follow rule to
the 100 IDENTITY outputs (shots NOT transformed): naming per style (averaged over the 5 styles weighted as in the probe set),
gateway, chain, edgelabel (only identity items whose gold has edge labels), direction (T = reversed gold, computed here).
Syntax has no spontaneous analogue (identity outputs are asked for DOT and shown DOT). Usage: sfr_spont.py OUT_JSON arm=dir ..."""
import json, glob, sys, random, math, collections, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import schemes as S
import score_sfr as SC
meta = json.load(open(Path(__file__).parent / 'a1_inputs/sfr_meta.json'))
def wilson(k, n, z=1.96):
    if not n: return [None, None]
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]
def boot(v, B=2000):
    if not v: return [None, None]
    r = random.Random(0); m = sorted(sum(r.choice(v) for _ in v) / len(v) for _ in range(B)); return [round(m[int(.025 * B)], 3), round(m[int(.975 * B)], 3)]
styles = collections.Counter((m['scheme'] if isinstance(m['scheme'], dict) else eval(m['scheme']))['naming'] for m in meta.values() if m['family'] == 'naming')
out = {}
for spec in sys.argv[2:]:
    arm, d = spec.split('=', 1); outs = SC.load(d)
    rows = [r for f in glob.glob(f'../results/condor_sync_20261209/sfr_*_{arm}_rows.json') for r in json.load(open(f))]
    tab = {}
    for fam in ('naming', 'gateway', 'chain', 'direction', 'edgelabel', 'syntax'):
        v = [r for r in rows if r['fam'] == fam]; k = sum(r['follow'] for r in v)
        ft = [r['f_target'] for r in v if r['f_target'] is not None]; fg = [r['f_gold'] for r in v if r['f_gold'] is not None]
        tab[fam] = dict(n=len(v), follow=round(k / len(v), 3), follow_ci=wilson(round(k), len(v)), exact=round(sum(r['exact'] for r in v) / len(v), 3),
                        f_target=round(sum(ft) / len(ft), 3) if ft else None, f_target_ci=boot(ft),
                        f_gold=round(sum(fg) / len(fg), 3) if fg else None)
    sp = collections.defaultdict(list)
    for rid, m in meta.items():
        if m['family'] != 'identity' or rid not in outs: continue
        text = outs[rid]; syn, g = SC.graph_of(text)
        ok = g is not None and bool(g.nodes)
        labs = [S.norm(l) for l in g.nodes.values()] if ok else []
        sp['naming'].append(sum(styles[s] * (ok and sum(SC.STYLE[s](l) for l in labs) >= .8 * len(labs)) for s in styles) / sum(styles.values()))
        sp['gateway'].append(float(ok and any(l.lower() in ('split', 'merge') for l in labs)))
        sp['chain'].append(float(ok and any(' / ' in l for l in labs)))
        gg = S.from_dot(m['gold'])
        if any(l for _, _, l in gg.edges):
            sp['edgelabel'].append(float(ok and all(l is None for _, _, l in g.edges) and any(l.lower() in {S.norm(x).lower() for _, _, x in gg.edges if x} for l in labs)))
        try:
            rev = S.to_dot(S.direction(gg, 'reverse'))
            sp['direction'].append(float(SC.ef1(rev, text) > SC.ef1(m['gold'], text)) if text else 0.0)
        except Exception:
            sp['direction'].append(0.0)
    for fam, v in sp.items():
        tab[fam]['spontaneous'] = round(sum(v) / len(v), 3); tab[fam]['spontaneous_n'] = len(v)
        tab[fam]['spontaneous_ci'] = wilson(round(sum(v)), len(v)) if fam != 'naming' else boot(v)
    g = [r for r in rows if r['fam'] in ('naming', 'gateway', 'chain', 'direction', 'edgelabel')]
    tab['SFR_graph'] = dict(n=len(g), value=round(sum(r['follow'] for r in g) / len(g), 3), ci=wilson(sum(r['follow'] for r in g), len(g)))
    a = [r for r in rows if r['fam'] != 'identity']
    tab['SFR'] = dict(n=len(a), value=round(sum(r['follow'] for r in a) / len(a), 3), ci=wilson(sum(r['follow'] for r in a), len(a)))
    out[arm] = tab; print(arm, json.dumps({k: (v.get('follow'), v.get('spontaneous')) if 'follow' in v else v['value'] for k, v in tab.items()}), flush=True)
json.dump(out, open(sys.argv[1], 'w'), indent=1)
