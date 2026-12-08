"""Item-by-item equality of condor/eval/metric.py with the research-tree scorer that produced the 2026-12-08 numbers.
Usage: python check_against_frozen.py RESEARCH_ROOT OUTPUT_DIR GOLD_KIND GOLD_FILE [N]
  GOLD_KIND = t2a (holdout_private.json) | paged (paged_test_dot.jsonl); OUTPUT_DIR holds NNN.json completions."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
import metric as NEW  # noqa: E402

root, outd, kind, gf = sys.argv[1:5]; n = int(sys.argv[5]) if len(sys.argv) > 5 else 10 ** 9
sys.path.insert(0, root)
from research.diagnostics import decode_postprocess_20261206 as P  # noqa: E402
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
if kind == 't2a':
    golds = [NEW.gold_text2arch(s) for s in json.loads(Path(gf).read_text())]
else:
    golds = [NEW.gold_paged(json.loads(l)) for l in Path(gf).read_text().splitlines() if l.strip()]
bad = checked = 0
for k, g in enumerate(golds[:n]):
    p = Path(outd) / f'{k:03d}.json'
    comp = (json.loads(p.read_text()) if p.exists() else {}).get('completion') or ''
    a_dot = P.dot_of(comp) if comp else None
    sd, _ = P.salvage(comp); sd = P.dot_of('```dot\n' + sd + '\n```') if sd else None
    a = C.score(g, a_dot, 'canonical')
    if sd:
        b = C.score(g, sd, 'canonical')
        if b['status'] == 'ok' or a['status'] != 'ok':
            a = b
    b = NEW.score_completion(g, comp)
    checked += 1
    same = a['status'] == b['status'] and (a['status'] == 'gt_unparsable' or a['strict'] == b['strict'])
    bad += not same
    if not same:
        print('DIFF', k, a.get('strict'), b.get('strict'), a['status'], b['status'])
print(json.dumps(dict(checked=checked, differences=bad)))
