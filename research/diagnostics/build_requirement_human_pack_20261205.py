"""Build the 30-source human annotation pack (Part A/B) for requirement_eval_bestofn_20261205.

Local only: Graphviz renders the official reference DOT; no model/API. Part C (draft judgments) is
appended after drafts exist. Annotators never see model drafts in Part A/B.
"""
import csv
import html
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from research.diagnostics.dot_transport_reader import decode_pipe_lines  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'research/results/primmorph_requirement_eval_sources_20261205_v1/private_sources.json'
OUT = ROOT / 'research/annotations/requirement_eval_human_pack_20261205'


def dot_json(dot):
    p = subprocess.run(['dot', '-Tjson0'], input=dot, capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise ValueError(p.stderr[:300])
    return json.loads(p.stdout)


def label(obj):
    lab = obj.get('label', obj.get('name', ''))
    return obj.get('name', '') if lab in ('', '\\N') else lab.replace('\\n', ' ').replace('\n', ' ')


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    rows = [s for s in json.loads(SRC.read_text()) if s.get('human_pack')]
    rows.sort(key=lambda s: s['rank'])
    (OUT / 'sources').mkdir(parents=True)
    part_a, part_b, cards, failures = [], [], [], []
    for n, s in enumerate(rows, 1):
        sid = f'S{n:02d}'
        folder = OUT / 'sources' / sid
        folder.mkdir()
        desc = s['raw']['Cleaned Description'].replace('||', '\n').strip()
        (folder / 'description.txt').write_text(desc + '\n')
        dot = s['raw']['Dot code'].strip()
        try:
            dot = decode_pipe_lines(dot)
            dot = dot['code']
        except ValueError as exc:
            dot = f'// transport decode failed: {exc}'
        img = folder / 'reference.png'
        status = 'ok'
        try:
            r = subprocess.run(['dot', '-Tpng', '-Gdpi=110', '-o', str(img)], input=dot, capture_output=True, text=True, timeout=60)
            if r.returncode:
                raise ValueError(r.stderr[:300])
            g = dot_json(dot)
            names = {o['_gvid']: label(o) for o in g.get('objects', []) if 'nodes' not in o}
            edges = g.get('edges', [])
        except Exception as exc:  # retained in denominator
            status, edges, names = f'render_failed: {exc}', [], {}
            failures.append(sid)
        for k, e in enumerate(edges, 1):
            part_a.append({'source': sid, 'edge': f'{sid}-E{k:02d}', 'from': names.get(e['tail'], '?'), 'to': names.get(e['head'], '?'),
                           'edge_label': e.get('label', ''),
                           'A1_confirmable_from_text (Y/N/?)': '', 'A2_verbatim_evidence': '',
                           'A3_acceptable_alternative_representation': '', 'notes': ''})
        for k in range(1, 16):
            part_b.append({'source': sid, 'req': f'{sid}-R{k:02d}', 'type (entity/relation)': '', 'from_or_entity': '', 'to': '',
                           'verbatim_evidence': '', 'status (explicit/implied/example_only)': '', 'allowed_equivalents': ''})
        cards.append((sid, desc, status, len(edges)))
    cols_a, cols_b = list(part_a[0]), list(part_b[0])
    for name, cols, data in (('partA_reference_edges.csv', cols_a, part_a), ('partB_requirements.csv', cols_b, part_b)):
        with open(OUT / name, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(data)
    body = ''.join(
        f'<section><h2>{sid}</h2><p class="d">{html.escape(desc)}</p>'
        + (f'<img src="sources/{sid}/reference.png" alt="reference {sid}">' if st == 'ok' else f'<p>渲染失败：{html.escape(st)}</p>')
        + f'<p>参考边数：{ne}</p></section>'
        for sid, desc, st, ne in cards)
    (OUT / 'index.html').write_text(
        '<!doctype html><meta charset="utf-8"><title>Requirement annotation pack</title>'
        '<style>body{font-family:sans-serif;max-width:1100px;margin:auto}img{max-width:100%;border:1px solid #ccc}'
        '.d{white-space:pre-wrap;background:#f6f6f6;padding:8px}section{margin-bottom:48px}</style>'
        '<h1>标注包 / Annotation pack (30 sources)</h1>' + body)
    (OUT / 'manifest.json').write_text(json.dumps(dict(
        sources=[dict(sid=sid, edges=ne, status=st) for sid, _, st, ne in cards],
        part_a_rows=len(part_a), render_failures=failures), indent=1))
    (SRC.parent / 'human_pack_key_private.json').write_text(json.dumps({f'S{n:02d}': s['id'] for n, s in enumerate(rows, 1)}, indent=1))
    print(json.dumps(dict(sources=len(cards), part_a=len(part_a), failures=failures)))


if __name__ == '__main__':
    main()
