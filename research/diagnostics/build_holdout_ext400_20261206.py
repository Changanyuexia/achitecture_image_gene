"""Extend the RSI selection holdout from 100 to 500 Text2Arch training-split sources (2026-12-06).

400 new rows from dot3.tsv (training split). Exclusions: papers of the 2000 RSI training-pool sources (r0/r1/r2/r3
pools, gold-SFT ladder), papers of holdout100, the 12-05 exposure list, dev40 / confirmation / requirement-eval /
human-pack papers. One row per paper (also disjoint from holdout100 papers); reference DOT must parse with the
official reader; non-empty description. rank = sha256(SEED + ':' + File Name); first 400 eligible.
Same fields as holdout100 (id = File Name, paper, difficulty, description = Cleaned Description, dot = Dot code).
Primary metric fixed before any scoring: canonical strict Edge F1 (edge_f1_canonical_20261206), paired bootstrap
(10,000 resamples) and sign-flip permutation test vs r0, on all 500 (holdout100 + ext400).
Note: the full-train gold SFT control (63,795 rows) includes these rows, as it includes holdout100."""
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import official_text2arch_eval_20261206 as O  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
TSV = ROOT / 'research/external_data/text2arch_official/dot3.tsv'
SRC = R / 'primmorph_requirement_eval_sources_20261205_v1'
OUT = R / 'primmorph_rsi_holdout_ext400_20261206_v1'
SEED, N = 'rsi-holdout-ext400-20261206', 400


def paper_of(name):
    return name.split('-Figure')[0].split('v')[0] if '-Figure' in name else name


def main(r3_inputs):
    if OUT.exists():
        raise FileExistsError(OUT)
    csv.field_size_limit(10 ** 9)
    with TSV.open(newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    pool = []
    for f in ('primmorph_selector_train_20261205_v1', 'primmorph_restem_r2pool_20261206_v1', 'primmorph_restem_ext1200_20261206_v1'):
        pool += json.loads((R / f / 'train_sources_private.json').read_text())
    hold = json.loads((R / 'primmorph_rsi_holdout100_20261206_v1/holdout_private.json').read_text())
    r3 = json.loads(Path(r3_inputs).read_text())
    dev = json.loads((R / 'primmorph_bestofn_dev40_20261205_v1/bundle/inputs.json').read_text())
    excl = {s['paper'] for s in pool} | {s['paper'] for s in hold} | {paper_of(x['id']) for x in r3 + dev}
    excl |= set(json.loads((SRC / 'exposure_papers.json').read_text()))
    excl |= {r['paper'] for r in json.loads((SRC / 'private_sources.json').read_text())}
    excl |= {paper_of(x) for x in json.loads((SRC / 'human_pack_key_private.json').read_text()).values()}
    used_ids = {s['id'] for s in pool + hold} | {x['id'] for x in r3 + dev}
    ranked = sorted(range(len(rows)), key=lambda i: hashlib.sha256(f"{SEED}:{rows[i]['File Name']}".encode()).hexdigest())
    chosen, seen, skipped = [], set(), dict(excluded_paper=0, dup_paper=0, ref_unparsable=0, empty_desc=0)
    for i in ranked:
        r = rows[i]
        paper = paper_of(r['File Name'])
        if paper in excl or r['File Name'] in used_ids:
            skipped['excluded_paper'] += 1; continue
        if paper in seen:
            skipped['dup_paper'] += 1; continue
        if not r['Cleaned Description'].strip():
            skipped['empty_desc'] += 1; continue
        gold = normalize_dot(r['Dot code'].strip().strip('"'))
        if O.item(gold, gold)['status'] != 'ok':
            skipped['ref_unparsable'] += 1; continue
        seen.add(paper)
        chosen.append(dict(id=r['File Name'], paper=paper, difficulty=r['Difficulty'], description=r['Cleaned Description'], dot=r['Dot code']))
        if len(chosen) == N:
            break
    OUT.mkdir(parents=True)
    (OUT / 'inputs.json').write_text(json.dumps([dict(id=c['id'], description=c['description']) for c in chosen], ensure_ascii=False))
    (OUT / 'holdout_private.json').write_text(json.dumps(chosen, ensure_ascii=False))
    diff = {}
    for c in chosen:
        diff[c['difficulty']] = diff.get(c['difficulty'], 0) + 1
    meta = dict(seed=SEED, n=len(chosen), rows_total=len(rows), excluded_papers=len(excl), skipped_before_fill=skipped, difficulty=diff,
                primary_metric='canonical strict Edge F1, tau .5; paired bootstrap 10k + sign-flip permutation vs r0, n=500 (holdout100+ext400)',
                dot3_sha256=hashlib.sha256(TSV.read_bytes()).hexdigest(),
                inputs_sha256=hashlib.sha256((OUT / 'inputs.json').read_bytes()).hexdigest())
    (OUT / 'README.json').write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
