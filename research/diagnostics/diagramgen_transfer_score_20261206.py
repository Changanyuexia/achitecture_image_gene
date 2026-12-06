"""Score the DiagramGen zero-shot transfer (2026-12-06). CPU only.
dot44 mode: canonical strict graph Node/Edge F1 (tau .5, unparsable = 0) after the uniform decode post-processing of
decode_postprocess_20261206 (identical for all arms), parsable-only Edge, paired bootstrap vs r0.
both modes: code-similarity metrics in the families DiagramAgent reports, our pure-python re-implementations (NOT the
official script): ROUGE-L F1 over whitespace tokens, chrF (char 6-gram, beta 2), difflib similarity ratio; plus DOT
compile pass (graphviz) for DOT-reference items. LaTeX compile pass is merged from latex_compile.json if present.
Writes research/results/primmorph_diagramgen_transfer_20261206_v1/scores_v1.json and prints markdown tables."""
from collections import Counter
import difflib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import decode_postprocess_20261206 as P  # noqa: E402
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

T = ROOT / 'research/results/primmorph_diagramgen_transfer_20261206_v1'
ARMS = {'qwen3-8b/r0': T / 'remote_out/r0', 'qwen3-8b/r2': T / 'remote_out/r2', 'qwen3-8b/g2000': T / 'remote_out/g2000',
        'gpt-4o': T / 'remote_out/openai_gpt-4o'}
FENCE = re.compile(r'```[a-zA-Z0-9_+-]*\n(.*?)```', re.S)


def code_of(text):
    m = FENCE.findall(text or '')
    return max(m, key=len).strip() if m else (text or '').strip()


def rouge_l(a, b):
    x, y = a.split(), b.split()
    if not x or not y:
        return 0.0
    x, y = x[:3000], y[:3000]
    prev = [0] * (len(y) + 1)
    for xi in x:
        cur = [0]
        for j, yj in enumerate(y):
            cur.append(prev[j] + 1 if xi == yj else max(prev[j + 1], cur[j]))
        prev = cur
    l = prev[-1]; p, r = l / len(x), l / len(y)
    return 0.0 if l == 0 else 2 * p * r / (p + r)


def chrf(hyp, ref, n=6, beta=2.0):
    hyp, ref = hyp.replace(' ', ''), ref.replace(' ', '')
    ps, rs = [], []
    for k in range(1, n + 1):
        h = Counter(hyp[i:i + k] for i in range(len(hyp) - k + 1)); r = Counter(ref[i:i + k] for i in range(len(ref) - k + 1))
        if not h or not r:
            continue
        o = sum((h & r).values()); ps.append(o / sum(h.values())); rs.append(o / sum(r.values()))
    if not ps:
        return 0.0
    p, r = sum(ps) / len(ps), sum(rs) / len(rs)
    return 0.0 if p + r == 0 else (1 + beta ** 2) * p * r / (beta ** 2 * p + r)


UNDIR = re.compile(r'^\s*(strict\s+)?graph\b', re.I)


def as_digraph(dot):
    """The canonical scorer is directed-only. 3 DOT references (and some predictions) are undirected `graph`; for
    those, both sides are converted to digraph with '--' -> '->' (orientation then counts as declared). Documented."""
    if dot and UNDIR.match(dot):
        return UNDIR.sub(lambda m: (m.group(1) or '') + 'digraph', dot, count=1).replace('--', '->')
    return dot


def dot_compiles(code):
    try:
        return subprocess.run(['dot', '-Tsvg'], input=code, capture_output=True, text=True, timeout=30).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def main():
    refs = json.loads((T / 'references_private.json').read_text())
    lc = json.loads((T / 'latex_compile.json').read_text()) if (T / 'latex_compile.json').exists() else {}
    res = {'dot44': {}, 'native270': {}}; graph_rows = {}
    for arm, d in ARMS.items():
        for mode in ('dot44', 'native270'):
            items = [r for r in refs if mode == 'native270' or r['lang'] == 'dot']
            got = [json.loads((d / mode / f"{r['k']:03d}.json").read_text()) if (d / mode / f"{r['k']:03d}.json").exists() else None for r in items]
            if not any(got):
                continue
            rl, cf, sm, comp, rows = [], [], [], [], []
            for r, g in zip(items, got):
                text = (g or {}).get('completion') or ''
                code = code_of(text)
                rl.append(rouge_l(code, r['reference'])); cf.append(chrf(code, r['reference']))
                sm.append(difflib.SequenceMatcher(None, code[:8000], r['reference'][:8000], autojunk=False).ratio())
                if r['lang'] == 'dot':
                    comp.append(bool(code) and dot_compiles(code))
                else:
                    comp.append(lc.get(f"{arm}|{mode}|{r['k']}"))
                if mode == 'dot44':
                    gold = as_digraph(normalize_dot(r['reference'].strip()))
                    a = C.score(gold, as_digraph(P.dot_of(text)) if text else None, 'canonical')
                    sd, _ = P.salvage(text); sd = P.dot_of('```dot\n' + sd + '\n```') if sd else None
                    b = C.score(gold, as_digraph(sd), 'canonical') if sd else a
                    rows.append(b if (b['status'] == 'ok' or a['status'] != 'ok') else a)
            known = [c for c in comp if c is not None]
            v = dict(n=len(items), written=sum(g is not None for g in got), rouge_l=sum(rl) / len(rl), chrf=sum(cf) / len(cf),
                     difflib_sim=sum(sm) / len(sm), compile_pass=(sum(known) / len(known)) if known else None, compile_known=len(known))
            if mode == 'native270':
                for lang in ('dot', 'latex'):
                    idx = [i for i, r in enumerate(items) if r['lang'] == lang]
                    kn = [comp[i] for i in idx if comp[i] is not None]
                    v[lang] = dict(n=len(idx), rouge_l=sum(rl[i] for i in idx) / len(idx), chrf=sum(cf[i] for i in idx) / len(idx),
                                   compile_pass=(sum(kn) / len(kn)) if kn else None)
            if rows:
                ag = C.aggregate(rows, 'strict'); graph_rows[arm] = rows
                v.update(edge_f1=ag['edge_f1'], node_f1=ag['node_f1'], fail=ag['format_fail_rate'], edge_parsable=ag['edge_f1_parsable_only'])
            res[mode][arm] = v
    if 'qwen3-8b/r0' in graph_rows:
        base = graph_rows['qwen3-8b/r0']
        for arm, rows in graph_rows.items():
            if arm != 'qwen3-8b/r0':
                bt = M.boot([a['strict']['edge_f1'] - b['strict']['edge_f1'] for a, b in zip(rows, base) if a['status'] != 'gt_unparsable'])
                res['dot44'][arm]['edge_vs_r0'] = [bt['mean'], *bt['ci95']]
    (T / 'scores_v1.json').write_text(json.dumps(res, indent=1))
    f = lambda x: '—' if x is None else f'{x:.3f}'  # noqa: E731
    print('dot44 | arm | written | Edge (canon strict, post) | Node | fail | Edge parsable | ROUGE-L | chrF | compile | ΔEdge vs r0')
    for arm, v in res['dot44'].items():
        d = v.get('edge_vs_r0')
        print(f"| {arm} | {v['written']}/{v['n']} | {f(v.get('edge_f1'))} | {f(v.get('node_f1'))} | {f(v.get('fail'))} | {f(v.get('edge_parsable'))} | "
              f"{f(v['rouge_l'])} | {f(v['chrf'])} | {f(v['compile_pass'])} | " + (f'{d[0]:+.3f} [{d[1]:+.3f},{d[2]:+.3f}]' if d else '—'))
    print('native270 | arm | written | ROUGE-L all | chrF all | DOT44 ROUGE-L/chrF/compile | LaTeX226 ROUGE-L/chrF/compile')
    for arm, v in res['native270'].items():
        print(f"| {arm} | {v['written']}/{v['n']} | {f(v['rouge_l'])} | {f(v['chrf'])} | {f(v['dot']['rouge_l'])}/{f(v['dot']['chrf'])}/{f(v['dot']['compile_pass'])} | "
              f"{f(v['latex']['rouge_l'])}/{f(v['latex']['chrf'])}/{f(v['latex']['compile_pass'])}")


if __name__ == '__main__':
    main()
