"""One decoding post-process applied identically to every arm (2026-12-06), so format failure can be separated from
content quality. No re-generation, CPU only.

salvage(completion):
  1. take the text from the first 'digraph'/'graph' keyword (strict or not) on;
  2. cut at the first position where the braces opened after that keyword are balanced again (the first complete
     closed graph); everything after it is dropped ("truncate");
  3. if the braces never close (generation hit the token/time cap), drop the last incomplete line and append the
     missing closing braces ("close"), i.e. keep every complete statement the model had emitted.
Returns (dot_text or None, mode in {none, truncate, close}).
Reports per arm: raw canonical strict (as before) and post-processed canonical strict, plus how many items each mode
changed. Writes research/results/primmorph_rsi_holdout100_20261206_v1/postprocess_v1.json."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
H = R / 'primmorph_rsi_holdout100_20261206_v1'
API = R / 'primmorph_zeroshot_api_20261206_v1/holdout100'
KW = re.compile(r'\b(?:strict\s+)?(?:di)?graph\b[^{]*\{', re.I)


def dot_of(text):
    for _ in range(2):  # graphviz parse can time out under load; retry once, then count as unparsable
        try:
            return M.dot_of(text)
        except subprocess.TimeoutExpired:
            pass
    return None


def salvage(text):
    if not text:
        return None, 'none'
    m = KW.search(text)
    if not m:
        return None, 'none'
    s = text[m.start():]
    depth, q, esc = 0, False, False
    for i, ch in enumerate(s):
        if q:
            esc = (ch == '\\' and not esc)
            if ch == '"' and not esc:
                q = False
            continue
        if ch == '"':
            q = True
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return s[:i + 1], 'truncate'
    body = s[:s.rfind('\n')] if '\n' in s else s
    d = 0; q = False; esc = False
    for ch in body:
        if q:
            esc = (ch == '\\' and not esc)
            if ch == '"' and not esc:
                q = False
            continue
        if ch == '"':
            q = True
        elif ch == '{':
            d += 1
        elif ch == '}':
            d -= 1
    if q or d <= 0:
        return None, 'none'
    return body + '\n' + '}' * d, 'close'


def main():
    src = json.loads((H / 'holdout_private.json').read_text())
    golds = [normalize_dot(s['dot'].strip().strip('"')) for s in src]
    arms = {f'qwen3-8b/{n}': H / 'remote_out' / n for n in ('r0', 'r1', 'r2', 'dpo', 'g208', 'g879', 'g2000')}
    arms.update({p.name: p for p in sorted(API.iterdir()) if p.is_dir()})
    out, base = {}, {}
    for name, d in arms.items():
        raw, post, modes = [], [], {'none': 0, 'truncate': 0, 'close': 0, 'changed_status': 0}
        for k, g in enumerate(golds):
            p = d / f'{k:03d}.json'
            rec = json.loads(p.read_text()) if p.exists() else {}
            comp = rec.get('completion') or ''
            a = C.score(g, dot_of(comp) if comp else None, 'canonical')
            sd, mode = salvage(comp)
            # same transport decoding as the raw score (decode_transport + parse), only the text span differs
            sd = dot_of('```dot\n' + sd + '\n```') if sd else None
            b = C.score(g, sd, 'canonical') if sd else a
            if a['status'] == 'ok' and b['status'] != 'ok':  # never make a parsable prediction worse
                b = a
            modes[mode] += 1; modes['changed_status'] += a['status'] != b['status']
            raw.append(a); post.append(b)
        ra, pa = C.aggregate(raw, 'strict'), C.aggregate(post, 'strict')
        base[name] = post
        out[name] = dict(raw_edge=ra['edge_f1'], raw_node=ra['node_f1'], raw_fail=ra['format_fail_rate'],
                         post_edge=pa['edge_f1'], post_node=pa['node_f1'], post_fail=pa['format_fail_rate'], modes=modes)
    r0 = base['qwen3-8b/r0']
    for name, rows in base.items():
        if name != 'qwen3-8b/r0':
            bt = M.boot([a['strict']['edge_f1'] - b['strict']['edge_f1'] for a, b in zip(rows, r0) if a['status'] != 'gt_unparsable'])
            out[name]['post_vs_r0'] = [bt['mean'], *bt['ci95']]
    (H / 'postprocess_v1.json').write_text(json.dumps(out, indent=1))
    print('| arm | raw Edge | raw fail | post Edge | post Node | post fail | status changed | Δ post vs r0-post [95% CI] |')
    print('|---|---|---|---|---|---|---|---|')
    for n, v in out.items():
        d = v.get('post_vs_r0')
        print(f"| {n} | {v['raw_edge']:.3f} | {v['raw_fail']:.0%} | {v['post_edge']:.3f} | {v['post_node']:.3f} | {v['post_fail']:.0%} | "
              f"{v['modes']['changed_status']} | " + (f'{d[0]:+.3f} [{d[1]:+.3f},{d[2]:+.3f}]' if d else '—') + ' |')


if __name__ == '__main__':
    print(salvage('```dot\ndigraph {\n a [label="x}"]\n a -> b\n}\n```\ntrailing'))
    print(salvage('digraph {\n subgraph cluster_0 {\n  a\n  b -> a\n  c [lab'))
    main()
