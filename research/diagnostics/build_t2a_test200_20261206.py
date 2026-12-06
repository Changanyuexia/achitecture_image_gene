"""Random 200-row calibration sample of the official Text2Arch test split (newTest.tsv), 2026-12-06.

Purpose: reproduce the official checkpoint / API baselines under the OFFICIAL configuration and the OFFICIAL README
evaluation script, for calibration against the paper. Eval only, nothing is selected or tuned on it.
Exclusions (disjoint from everything we use for decisions): papers in the 12-05 exposure list, the dev40 /
confirmation80 / human-pack papers, and rows whose reference DOT does not parse with the official reader.
One row per paper; rank = sha256(seed + row index); first 200 eligible. Public inputs (id + description) are separated
from private references."""
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import official_text2arch_eval_20261206 as O  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

TSV = ROOT / 'research/external_data/text2arch_official/newTest.tsv'
SRC = ROOT / 'research/results/primmorph_requirement_eval_sources_20261205_v1'
OUT = ROOT / 'research/results/primmorph_t2a_test200_20261206_v1'
SEED, N = 't2a-test200-calibration-20261206', 200


def paper_of(name):
    return name.split('-Figure')[0].split('v')[0] if '-Figure' in name else name


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    csv.field_size_limit(10 ** 9)
    with TSV.open(newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    exposed = set(json.loads((SRC / 'exposure_papers.json').read_text()))
    used = {r['paper'] for r in json.loads((SRC / 'private_sources.json').read_text())}
    used |= {paper_of(x) for x in json.loads((SRC / 'human_pack_key_private.json').read_text()).values()}
    ranked = sorted(range(len(rows)), key=lambda i: hashlib.sha256(f'{SEED}:{i}'.encode()).hexdigest())
    chosen, seen, skipped = [], set(), {'exposed_or_used': 0, 'dup_paper': 0, 'ref_unparsable': 0, 'empty_desc': 0}
    for i in ranked:
        r = rows[i]
        paper = paper_of(r['Image_Name'])
        if paper in exposed or paper in used:
            skipped['exposed_or_used'] += 1; continue
        if paper in seen:
            skipped['dup_paper'] += 1; continue
        if not r['Cleaned Description'].strip():
            skipped['empty_desc'] += 1; continue
        gold = normalize_dot(r['Dot code'].strip().strip('"'))
        if O.item(gold, gold)['status'] != 'ok':
            skipped['ref_unparsable'] += 1; continue
        seen.add(paper)
        chosen.append(dict(index=len(chosen), row=i, id=r['Image_Name'], paper=paper, difficulty=r['Difficulty'],
                           description=r['Cleaned Description'], dot=gold))
        if len(chosen) == N:
            break
    OUT.mkdir(parents=True)
    (OUT / 'inputs.json').write_text(json.dumps([dict(index=c['index'], id=c['id'], description=c['description']) for c in chosen], indent=1))
    (OUT / 'private_refs.json').write_text(json.dumps(chosen, indent=1))
    diff = {}
    for c in chosen:
        diff[c['difficulty']] = diff.get(c['difficulty'], 0) + 1
    meta = dict(seed=SEED, n=len(chosen), rows_total=len(rows), skipped_before_fill=skipped, difficulty=diff,
                newtest_sha256=hashlib.sha256(TSV.read_bytes()).hexdigest(),
                inputs_sha256=hashlib.sha256((OUT / 'inputs.json').read_bytes()).hexdigest())
    (OUT / 'selection.json').write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == '__main__':
    main()
