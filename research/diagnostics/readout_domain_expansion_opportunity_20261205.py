"""Readout for domain_expansion_opportunity_20261205 (CPU, no search, no model calls)."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import domain_expansion_opportunity_20261205 as exp  # noqa: E402
from research.diagnostics import run_spatial_evolution_recovery as rec  # noqa: E402

OUT = exp.OUT


def total(q):
    return sum(q['errors'].values()), sum(q['warnings'].values())


def degraded(before, after):
    """Categories whose count increased (category interchange under the scalar objective)."""
    out = {}
    for part in ('errors', 'warnings'):
        for k, v in after[part].items():
            if v > before[part].get(k, 0):
                out[k] = v - before[part].get(k, 0)
    return out


def main():
    protocol = json.loads((OUT / 'protocol.json').read_text())
    recs = [json.loads(p.read_text()) for p in sorted((OUT / 'records').glob('*.json'))]
    assert len(recs) == len(exp.jobs()), (len(recs), len(exp.jobs()))
    failed = [r for r in recs if r['status'] != 'complete']
    # independent re-score of every returned non-inherited best SVG
    v = rec.model.quality_contract.shape.cert.load_validator() if hasattr(rec.model.quality_contract.shape, 'cert') else None
    rescored, mismatch = 0, []
    for r in recs:
        if r['status'] == 'complete' and not r['best_inherited']:
            prog_parser = None
            row = next(x for x in protocol['inputs'] if x['key'] == r['key'])
            program = rec.SpatialProgram(row['svg'], json.loads(Path(row['graph']).read_text()))
            q = rec.model.full_quality(r['best_svg'], program.scene['parser'])
            rescored += 1
            if q != r['best_quality']:
                mismatch.append((r['key'], r['domain'], r['selection'], r['seed']))
    cells = defaultdict(list)
    for r in recs:
        cells[(r['domain'], r['selection'])].append(r)
    table = []
    for (domain, selection), rs in sorted(cells.items()):
        ok = [r for r in rs if r['status'] == 'complete']
        strict = sum(r['best_quality']['strict_passed'] for r in ok)
        improved = sum(total(r['best_quality']) < total(r['before']) for r in ok)
        worse_cat = sum(bool(degraded(r['before'], r['best_quality'])) for r in ok)
        crossing_added = sum(r['best_quality']['warnings'].get('edge_crossing', 0) > r['before']['warnings'].get('edge_crossing', 0) for r in ok)
        table.append(dict(domain=domain, selection=selection, trials=len(rs), failed=len(rs) - len(ok),
                          strict_trials=strict,
                          strict_inputs_any_seed=len({r['key'] for r in ok if r['best_quality']['strict_passed']}),
                          strict_inputs_all_seeds=sum(all(x['best_quality']['strict_passed'] for x in ok if x['key'] == k)
                                                      for k in {r['key'] for r in ok}),
                          defect_total_reduced=improved, category_degraded=worse_cat, crossing_added=crossing_added,
                          seconds=sum(r.get('seconds', 0) for r in rs), calls=sum(r.get('calls', 0) for r in ok),
                          unique=sum(r.get('unique', 0) for r in ok),
                          invalid=sum(r['statuses'].get('invalid', 0) for r in ok),
                          evaluated=sum(r['statuses'].get('evaluated', 0) for r in ok),
                          median_first_strict=(statistics.median([r['first_strict']['elapsed'] for r in ok if r['first_strict']])
                                               if any(r['first_strict'] for r in ok) else None)))
    per_input = defaultdict(dict)
    for r in recs:
        if r['status'] != 'complete':
            continue
        key = f"{r['domain']}/{r['selection']}"
        d = per_input[r['key']].setdefault(key, dict(strict=0, before=None, best=[]))
        d['strict'] += r['best_quality']['strict_passed']
        d['before'] = r['before']
        d['best'].append(dict(seed=r['seed'], errors=r['best_quality']['errors'], warnings=r['best_quality']['warnings'],
                              calls=r['calls'], moved=r['best_moved'], rerouted=r['best_rerouted']))
    # equal-evaluation control: best score after the minimum common number of evaluations
    eq = defaultdict(Counter)
    by = defaultdict(dict)
    for r in recs:
        if r['status'] == 'complete':
            by[(r['key'], r['domain'], r['seed'])][r['selection']] = r
    for (key, domain, seed), group in by.items():
        n = min(g['calls'] for g in group.values())
        for sel, g in group.items():
            best = g['before_score']
            for e in g['events']:
                if e.get('call') and e['call'] <= n and e['status'] == 'evaluated':
                    best = min(best, e['score'])
            eq[(domain, sel)]['strict_at_common_calls'] += int(best < 1)
            eq[(domain, sel)]['improved_at_common_calls'] += int(best < g['before_score'] - 1e-9 and int(best) < int(g['before_score']))
    readout = dict(table=table, per_input=per_input, equal_evaluation={f'{d}/{s}': dict(c) for (d, s), c in eq.items()},
                   failed=[(r['key'], r['domain'], r['selection'], r['seed'], r.get('error')) for r in failed],
                   rescored=rescored, rescore_mismatch=mismatch,
                   inactive=[x for x in protocol['inputs'] if not x['active']],
                   receipt=json.loads((OUT / 'run_receipt.json').read_text()) if (OUT / 'run_receipt.json').exists() else None)
    (OUT / 'readout.json').write_text(json.dumps(readout, indent=1, default=str))
    for t in table:
        print(json.dumps(t))
    print('equal_eval', json.dumps(readout['equal_evaluation']))
    print('failed', len(failed), 'rescored', rescored, 'mismatch', len(mismatch))
    for k, d in per_input.items():
        print(k, {kk: vv['strict'] for kk, vv in d.items()}, 'before', json.dumps(next(iter(d.values()))['before']['warnings']),
              json.dumps(next(iter(d.values()))['before']['errors']))


if __name__ == '__main__':
    main()
