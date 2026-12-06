"""Task B (2026-12-05): domain-expansion opportunity control, CPU only.

Reuses the frozen typed spatial substrate (evolution_spatial_program.SpatialProgram via the
v2 recovery subclass), the shared full-SVG quality contract and the same lexicographic score.
Nothing upstream is modified.  Factors:

  domain    : route = port-side + detour/waypoint genes, nodes fixed
              full  = route + node translation (spacing) genes
              (fixed finite domain is NOT rerun: 2026-12-01 proved it infeasible for the six
               fresh residuals; predicted slots keep their gated output.)
  selection : related = classical Shaw-relatedness LNS neighborhood (seed edge + nearest edges),
              random  = uniform edges, same size distribution,
              conflict= edges from witnessed conflict groups of the incumbent.

All arms share the same destroy/repair operator (resample masked genes of the neighborhood),
the same acceptance (score <= incumbent), the same wall-clock and per-compile cap, the same
seeds.  Classical building blocks only; not a novelty claim.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import run_spatial_evolution_recovery as rec  # noqa: E402

model = rec.model
R = ROOT / 'research/results'
OUT = R / 'primmorph_domain_expansion_opportunity_20261205_v1'
DOMAINS = ('route', 'full')
SELECTIONS = ('related', 'random', 'conflict')
SEEDS = (20261205, 20261206, 20261207)
SECONDS = 60.0
COMPILE_CAP = 1.0

PRED = R / 'primmorph_predicted_classical24_20261202_v1'


def inputs():
    rows = []
    for i in (10, 12, 14, 19, 21, 22):
        rows.append(dict(key=f'fresh{i:02d}', block='fresh_residual', active=True,
                         graph=str(R / f'primmorph_fresh_spatial24_20261201_v1/artifacts/{i}/source.json'),
                         svg=str(R / f'primmorph_fresh_route_controls24_20261201_v2/artifacts/{i}/cached_single.svg'),
                         fixed_domain='finite pool proved infeasible (2026-12-01 finite_route_feasibility)'))
    pred = {'qwen8b_04': (14, 'labels/14_original/output.svg'),
            'qwen8b_18': (21, 'baseline/artifacts/21/DOWN/output.svg')}
    for key, (scene, rel) in pred.items():
        rows.append(dict(key=key, block='predicted_gated_failure', active=True,
                         graph=str(PRED / f'baseline/artifacts/{scene:02d}/source.json'), svg=str(PRED / rel),
                         fixed_domain='guarded fixed selection output (ELK/Constrained/Full all failed)'))
    for key, reason in (('qwen8b_08', 'container boundaries: substrate unsupported'),
                        ('qwen8b_20', 'ambiguous edge-label ownership: substrate unsupported'),
                        ('qwen8b_22', 'container boundaries: substrate unsupported')):
        rows.append(dict(key=key, block='predicted_gated_failure', active=False, reason=reason))
    return rows


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Trial:
    def __init__(self, program, folder, domain, selection, seed, seconds):
        self.p, self.folder, self.domain, self.selection = program, folder, domain, selection
        self.rng = np.random.default_rng(seed)
        self.start = time.monotonic()
        self.deadline = self.start + seconds
        self.memo, self.events, self.calls = {}, [], 0
        routes = program.scene['routes']
        self.diagonal = math.hypot(*program.scene['bounds'][2:])
        length = sum(math.dist(a, b) for r in routes for a, b in zip(r['points'], r['points'][1:]))
        self.before = model.full_quality(program.svg, program.scene['parser'])
        self.before_score = model.quality_score(self.before, length, self.diagonal)
        self.mid = np.array([np.mean(np.asarray(r['points'], float), axis=0) for r in routes])
        self.cur = dict(key=program.key(program.initial), score=self.before_score, quality=self.before,
                        svg=program.svg, groups=program.groups(program.svg), length=length)
        self.best = dict(self.cur, inherited=True, elapsed=0.0, call=0)
        self.first_strict = None

    def neighborhood(self):
        m = len(self.p.scene['routes'])
        k = int(self.rng.integers(1, 4))
        if self.selection == 'conflict' and self.cur['groups']:
            g = list(self.cur['groups'][int(self.rng.integers(len(self.cur['groups'])))])
            if len(g) > 3:
                g = list(self.rng.choice(g, 3, replace=False))
            return [int(x) for x in g], 'witnessed'
        if self.selection == 'related':
            seed = int(self.rng.integers(m))
            order = np.argsort(np.linalg.norm(self.mid - self.mid[seed], axis=1), kind='stable')
            return [int(x) for x in order[:min(k, m)]], 'shaw'
        return [int(x) for x in self.rng.choice(m, min(k, m), replace=False)], ('uniform' if self.selection == 'random' else 'fallback_uniform')

    def genes(self, edges):
        genes = self.p.group_genes(edges)
        if self.domain == 'route':
            genes = [g for g in genes if g >= self.p.n]
        return genes

    def propose(self):
        edges, how = self.neighborhood()
        genes = self.genes(edges)
        child = np.asarray(self.cur['key']).copy()
        if not genes:
            return None, edges, how
        changed = False
        for g in genes:
            if self.rng.random() < .5:
                child[g] = self.rng.integers(self.p.bounds[g][1] + 1)
                changed = changed or child[g] != self.cur['key'][g]
        if not changed:
            g = int(self.rng.choice(genes))
            options = [v for v in range(self.p.bounds[g][1] + 1) if v != self.cur['key'][g]]
            child[g] = int(self.rng.choice(options))
        return tuple(int(x) for x in child), edges, how

    def evaluate(self, key):
        self.calls += 1
        if key in self.memo:
            return self.memo[key]
        t0 = time.monotonic()
        svg = self.folder / f'candidate_{self.calls:04d}.svg'
        entry = dict(status='invalid', score=1e12)
        try:
            info = self.p.compile(key, svg, min(self.deadline, t0 + COMPILE_CAP))
            q = model.full_quality(svg, self.p.scene['parser'])
            entry = dict(status='evaluated', score=model.quality_score(q, info['length'], self.diagonal),
                         quality=q, svg=str(svg), groups=self.p.groups(svg), length=info['length'],
                         moved=sum(1 for d in info['moves'].values() if any(d)), rerouted=len(info['rerouted']))
            if time.monotonic() >= self.deadline:
                entry['status'], entry['score'] = 'late', 1e12
        except model.InvalidProgram as exc:
            entry['error'] = str(exc)[:120]
        except TimeoutError:
            entry['status'] = 'compile_timeout'
        except Exception as exc:  # retained, candidate-level
            entry.update(status='exception', error=f'{type(exc).__name__}: {str(exc)[:120]}')
        entry['seconds'] = time.monotonic() - t0
        if entry['status'] != 'evaluated' and svg.exists():
            svg.unlink()
        self.memo[key] = entry
        return entry

    def run(self):
        while time.monotonic() < self.deadline:
            key, edges, how = self.propose()
            if key is None:
                self.events.append(dict(call=None, how=how, edges=edges, status='empty_neighborhood'))
                continue
            e = self.evaluate(key)
            ev = dict(call=self.calls, how=how, edges=edges, status=e['status'], score=e['score'],
                      elapsed=time.monotonic() - self.start)
            if e['status'] == 'evaluated':
                ev['warnings'] = e['quality']['warnings']; ev['errors'] = e['quality']['errors']
                if e['score'] <= self.cur['score']:
                    self.cur = dict(key=key, score=e['score'], quality=e['quality'], svg=e['svg'],
                                    groups=e['groups'], length=e['length'])
                    ev['accepted'] = True
                if e['score'] < self.best['score']:
                    self.best = dict(self.cur, inherited=False, elapsed=ev['elapsed'], call=self.calls,
                                     moved=e['moved'], rerouted=e['rerouted'])
                if e['quality']['strict_passed'] and self.first_strict is None:
                    self.first_strict = dict(call=self.calls, elapsed=ev['elapsed'])
            self.events.append(ev)
        statuses = {}
        for e in self.memo.values():
            statuses[e['status']] = statuses.get(e['status'], 0) + 1
        keep = {self.best['svg']} if not self.best.get('inherited') else set()
        for e in self.memo.values():  # keep only the best artifact to bound disk use
            if e.get('svg') and e['svg'] not in keep and Path(e['svg']).exists():
                Path(e['svg']).unlink()
        return dict(seconds=time.monotonic() - self.start, calls=self.calls, unique=len(self.memo),
                    statuses=statuses, before=self.before, before_score=self.before_score,
                    best_quality=self.best['quality'], best_score=self.best['score'],
                    best_svg=self.best['svg'], best_inherited=self.best.get('inherited', False),
                    best_elapsed=self.best['elapsed'], best_call=self.best['call'],
                    best_moved=self.best.get('moved', 0), best_rerouted=self.best.get('rerouted', 0),
                    best_length=self.best['length'], first_strict=self.first_strict,
                    best_genome=list(self.best['key']), events=self.events)


def jobs():
    out = []
    for row in inputs():
        if not row['active']:
            continue
        for seed in SEEDS:
            for domain in DOMAINS:
                for selection in SELECTIONS:
                    out.append((row['key'], domain, selection, seed))
    return out


def freeze():
    OUT.mkdir(exist_ok=False)
    rows = inputs()
    for r in rows:
        if r['active']:
            r['svg_sha256'], r['graph_sha256'] = digest(r['svg']), digest(r['graph'])
    files = [Path(__file__), Path(model.__file__), Path(rec.__file__), Path(rec.parent.__file__)]
    protocol = dict(created='2026-12-05', domains=DOMAINS, selections=SELECTIONS, seeds=SEEDS,
                    seconds_per_trial=SECONDS, compile_cap=COMPILE_CAP, inputs=rows,
                    sources={str(p.resolve()): digest(p) for p in files},
                    objective='10000*errors+warnings+bounded length tie-break (same as 2026-12-01 pilot)',
                    acceptance='score <= incumbent; best by strict score decrease',
                    boundary='CPU only, 0 API/GPU/model calls. Exposed development sources; fixed finite domain '
                             'not rerun (proved infeasible). Predicted slots use this flat contract, which differs '
                             'from the predicted_classical24 measured/attribute qualification gate.')
    (OUT / 'protocol.json').write_text(json.dumps(protocol, indent=1))
    print(json.dumps(dict(frozen=True, jobs=len(jobs()))))


def run_one(job):
    key, domain, selection, seed = job
    rec_path = OUT / 'records' / f'{key}__{domain}__{selection}__{seed}.json'
    if rec_path.exists():
        return 'exists'
    protocol = json.loads((OUT / 'protocol.json').read_text())
    row = next(r for r in protocol['inputs'] if r['key'] == key)
    folder = OUT / 'artifacts' / key / domain / selection / str(seed)
    folder.mkdir(parents=True, exist_ok=False)
    result = dict(key=key, domain=domain, selection=selection, seed=seed, block=row['block'])
    try:
        if digest(row['svg']) != row['svg_sha256']:
            raise ValueError('input hash changed')
        program = rec.SpatialProgram(row['svg'], json.loads(Path(row['graph']).read_text()))
        result.update(Trial(program, folder, domain, selection, seed, SECONDS).run(), status='complete')
    except Exception as exc:
        result.update(status='failed', error=f'{type(exc).__name__}: {exc}', trace=traceback.format_exc()[-2000:])
    (OUT / 'records').mkdir(exist_ok=True)
    rec_path.write_text(json.dumps(result))
    q = result.get('best_quality') or {}
    return f"{key} {domain} {selection} {seed} {result['status']} strict={q.get('strict_passed')} calls={result.get('calls')}"


def run(workers):
    from concurrent.futures import ProcessPoolExecutor
    protocol = json.loads((OUT / 'protocol.json').read_text())
    for p, h in protocol['sources'].items():
        if digest(p) != h:
            raise ValueError('source changed: ' + p)
    todo = jobs()
    rng = np.random.default_rng(0)
    order = rng.permutation(len(todo))  # interleave arms so CPU contention is shared
    todo = [todo[i] for i in order]
    t0 = time.monotonic()
    with ProcessPoolExecutor(workers) as ex:
        for line in ex.map(run_one, todo):
            print(f'[{time.monotonic()-t0:7.1f}s] {line}', flush=True)
    (OUT / 'run_receipt.json').write_text(json.dumps(dict(jobs=len(todo), workers=workers,
                                                          wall_seconds=time.monotonic() - t0)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=('freeze', 'run', 'one'))
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    if a.stage == 'freeze':
        freeze()
    elif a.stage == 'run':
        run(a.workers)
