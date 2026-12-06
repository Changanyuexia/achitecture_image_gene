"""Freeze >100 unexposed Text2Arch newTest sources for the requirement-evaluation line (2026-12-05).

Source IDs and raw rows only: no parsing for quality, no model/API/GPU. Exposure is the existing
conservative local scan (fresh_spatial_screen.exposure + freeze_query_confirmation_sources
supplements), EXCEPT that the blanket "all newTest papers are exposed" rule is removed so that
newTest rows never touched locally become eligible. manual99 papers stay excluded. dot3.tsv turned out to contain
almost every newTest row (it is a superset), so DOT dedup against it is only recorded, not used.
Difficulty-stratified, hash-ranked; development 40 / confirmation 80; the 30-source human
annotation pack is drawn from confirmation by the same rank.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import fresh_spatial_screen as screen  # noqa: E402
from research.diagnostics import freeze_query_confirmation_sources as qc  # noqa: E402

corpus = screen.corpus
OUT = ROOT / 'research/results/primmorph_requirement_eval_sources_20261205_v1'
SEED = 'requirement-eval-sources-20261205-v1'
QUOTA = {'development': {'Easy': 21, 'Medium': 13, 'Hard': 6},
         'confirmation': {'Easy': 43, 'Medium': 26, 'Hard': 11}}
PACK = {'Easy': 16, 'Medium': 10, 'Hard': 4}
NEWTEST = corpus.DATA / 'newTest.tsv'


def rank(value):
    return hashlib.sha256((SEED + ':' + value).encode()).hexdigest()


def exposure():
    real_rows = corpus.rows

    def rows(path):
        if Path(path) == NEWTEST:
            return []  # do not blanket-exclude newTest; real local exposure is scanned below
        return real_rows(path)

    with patch.object(corpus, 'rows', rows):
        e = screen.exposure()
    qc.scan_supplements(ROOT, e, qc.CAPS)
    # Earlier selectors stored blanket exclusion lists (all newTest papers) in manifests; those lists record a
    # selection rule, not usage. Recompute newTest exposure from every scanned file with only large
    # exclusion-named list fields removed; all other content and every path/file name still counts.
    nt = {corpus.paper(r['File Name']) for r in real_rows(NEWTEST)} - {None}
    found, blanket = set(), []

    def strip(value, key=''):
        if isinstance(value, dict):
            return {k: strip(v, k) for k, v in value.items()}
        if isinstance(value, list):
            if len(value) > 1000 and any(w in key.lower() for w in ('exclu', 'forbid', 'exposed', 'blocked')):
                blanket.append(key)
                return []
            return [strip(v, key) for v in value]
        return value

    paths = set(e['files']) | {str(ROOT / s['path']) for s in e.get('supplements', []) if s.get('status') == 'scanned'}
    for p in sorted(paths):
        path = Path(p)
        if path == NEWTEST:
            continue
        corpus.collect_ids(str(path), found)
        try:
            text = path.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError):
            continue
        if path.suffix in ('.json', '.jsonl'):
            try:
                values = ([json.loads(x) for x in text.splitlines() if x.strip()] if path.suffix == '.jsonl'
                          else [json.loads(text)])
            except ValueError:
                corpus.collect_ids(text, found); continue
            for v in values:
                corpus.collect_ids(strip(v), found)
        else:
            corpus.collect_ids(text, found)
    for relative in ('research', 'paper', 'dataset_build'):  # every file/folder name anywhere in these trees
        for folder, dirs, names in __import__('os').walk(ROOT / relative):
            dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', '.venv312', '__pycache__')]
            for name in dirs + names:
                corpus.collect_ids(name, found)
    for path in (ROOT / 'research/external_cache/text2arch/manual.tsv',):
        for row in real_rows(path):
            pid = corpus.paper(row['File Name'])
            if pid:
                found.add(pid)
    e['newtest_exposed'] = sorted(nt & found)
    e['blanket_fields_removed'] = len(blanket)
    e['papers'] = sorted((set(e['papers']) - nt) | (nt & found))
    return e


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    t0 = time.monotonic()
    e = exposure()
    excluded = set(e['papers'])
    dot3_codes = {corpus.code_hash(r['Dot code'].strip()) for r in corpus.rows(corpus.DATA / 'dot3.tsv')}
    stats, by_paper = Counter(), {}
    for row in corpus.rows(NEWTEST):
        stats['rows'] += 1
        pid = corpus.paper(row['File Name'])
        dot = row['Dot code'].strip()
        if not pid:
            stats['unknown_paper'] += 1; continue
        if pid in excluded:
            stats['locally_exposed_or_manual99'] += 1; continue
        stats['also_in_dot3_superset'] += corpus.code_hash(dot) in dot3_codes  # dot3 contains newTest; recorded only
        try:
            n = int(row['Node_Count'])
        except ValueError:
            stats['bad_node_count'] += 1; continue
        if not (3 <= n <= 60) or '->' not in dot or row['Difficulty'] not in PACK:
            stats['outside_guard'] += 1; continue
        old = by_paper.get(pid)
        if old is None or rank(row['File Name']) < rank(old['File Name']):
            by_paper[pid] = row
    strata = defaultdict(list)
    for pid, row in by_paper.items():
        strata[row['Difficulty']].append((rank(row['File Name']), pid, row))
    for v in strata.values():
        v.sort(key=lambda t: t[0])
    stats['eligible_unique_papers'] = len(by_paper)
    selected, cursor = [], Counter()
    for split in ('development', 'confirmation'):
        for diff, k in QUOTA[split].items():
            pool = strata[diff][cursor[diff]:cursor[diff] + k]
            if len(pool) < k:
                raise ValueError('insufficient eligible sources; no backfill: %s %s' % (dict(stats), {d: len(v) for d, v in strata.items()}))
            cursor[diff] += k
            for r, pid, row in pool:
                selected.append(dict(split=split, difficulty=diff, paper=pid, id=row['File Name'], rank=r, raw=row))
    confirm = sorted([s for s in selected if s['split'] == 'confirmation'], key=lambda s: s['rank'])
    pack, used = [], Counter()
    for s in confirm:
        if used[s['difficulty']] < PACK[s['difficulty']]:
            used[s['difficulty']] += 1; s['human_pack'] = True; pack.append(s['id'])
    for i, s in enumerate(sorted(selected, key=lambda s: (s['split'] != 'development', s['rank']))):
        s['index'] = i
    assert len({s['paper'] for s in selected}) == len(selected) == 120
    assert not {s['paper'] for s in selected} & excluded and len(pack) == 30
    OUT.mkdir(parents=True)
    (OUT / 'private_sources.json').write_text(json.dumps(sorted(selected, key=lambda s: s['index']), ensure_ascii=False, indent=1))
    (OUT / 'exposure_papers.json').write_text(json.dumps(sorted(excluded)))
    (OUT / 'selection.json').write_text(json.dumps(dict(
        seed=SEED, stats=dict(stats), quota=QUOTA, human_pack_quota=PACK, human_pack=pack,
        newtest_sha256=corpus.digest(NEWTEST), dot3_sha256=corpus.digest(corpus.DATA / 'dot3.tsv'),
        exposure_files=len(e['files']), exposure_supplements=len(e.get('supplements', [])),
        exposure_skipped=e.get('skipped', []), seconds=time.monotonic() - t0,
        boundary=('Unexposed only w.r.t. recorded local identifiers at scan time. newTest is the official Text2Arch '
                  'test split; checkpoint training membership is unverified (dot3.tsv is a superset containing ~all newTest rows, so DOT dedup against it is not informative). '
                  'Not a license grant. Confirmation split must be evaluated once, after protocol freeze.')), indent=1))
    print(json.dumps(dict(stats=stats, pack=len(pack), seconds=round(time.monotonic() - t0, 1))))


if __name__ == '__main__':
    main()
