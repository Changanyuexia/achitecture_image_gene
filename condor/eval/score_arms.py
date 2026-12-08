"""Score generation outputs of several arms on Text2Arch holdout500 and PAGED test, with paired tests against baselines.
Usage:
  TEXT2ARCH_REPO=... python score_arms.py --t2a-gold H100_holdout_private.json E400_holdout_private.json \
      --paged-gold paged_test_dot.jsonl --arm M1:OUT/M1/h100,OUT/M1/e400,OUT/M1/paged --arm r0:...,...,... \
      --baseline r0 --baseline gfull --out scores.json
An arm path may be '-' to skip a benchmark. Output dirs hold NNN.json files {"id", "completion"} indexed like the gold.
Reports Edge/Node F1 (canonical strict, unparsable = 0), parsable-only means, format-fail rate, PAGED branch-edge F1,
and for every arm vs every baseline: paired bootstrap mean/95% CI (10k) and sign-flip permutation p (10k)."""
import argparse, json, os
from multiprocessing import Pool
from pathlib import Path
import metric as Mt


def one(job):
    gold, path, branch = job
    p = Path(path); rec = json.loads(p.read_text()) if p.exists() else {}
    r = Mt.score_completion(gold, rec.get('completion'), branch); r['id'] = rec.get('id'); return r


def cmp(a, b, key):
    d = [x[key] - y[key] for x, y in zip(a, b) if x.get(key) is not None and y.get(key) is not None]
    bt = Mt.boot(d); bt['perm_p'] = Mt.perm_p(d); bt['n'] = len(d); return bt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--t2a-gold', nargs=2); ap.add_argument('--paged-gold'); ap.add_argument('--arm', action='append', required=True)
    ap.add_argument('--baseline', action='append', default=[]); ap.add_argument('--out', required=True)
    a = ap.parse_args(); pool = Pool(int(os.environ.get('NPROC', '16')))
    golds = {}
    if a.t2a_gold:
        parts = [[Mt.gold_text2arch(s) for s in json.loads(Path(f).read_text())] for f in a.t2a_gold]
        golds['t2a'] = parts
    if a.paged_gold:
        golds['paged'] = [[Mt.gold_paged(json.loads(l)) for l in Path(a.paged_gold).read_text().splitlines() if l.strip()]]
    arms = {}
    for spec in a.arm:
        name, paths = spec.split(':', 1); ps = paths.split(',')
        arms[name] = {'t2a': ps[:2], 'paged': ps[2:3]}
    res, rows = {}, {}
    for bench, parts in golds.items():
        for name, dirs in arms.items():
            if any(d == '-' for d in dirs[bench]) or len(dirs[bench]) != len(parts):
                continue
            jobs = [(g, str(Path(d) / f'{k:03d}.json'), bench == 'paged') for d, gs in zip(dirs[bench], parts) for k, g in enumerate(gs)]
            rows.setdefault(bench, {})[name] = pool.map(one, jobs, chunksize=4)
            res.setdefault(bench, {})[name] = dict(Mt.aggregate(rows[bench][name]), missing=sum(r['id'] is None for r in rows[bench][name]))
            print(bench, name, json.dumps(res[bench][name]), flush=True)
    for bench, by in rows.items():
        for base in a.baseline:
            if base not in by:
                continue
            for name, r in by.items():
                if name == base:
                    continue
                ev = lambda rs: [dict(v=x['strict']['edge_f1']) if x['status'] != 'gt_unparsable' else {} for x in rs]  # noqa: E731
                c = {'edge': cmp(ev(r), ev(by[base]), 'v')}
                if bench == 'paged':
                    c['branch'] = cmp(r, by[base], 'branch_f1')
                res.setdefault('vs', {}).setdefault(bench, {}).setdefault(base, {})[name] = c
    Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
